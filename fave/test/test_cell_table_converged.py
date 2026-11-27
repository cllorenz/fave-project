#!/usr/bin/env python3

# -*- coding: utf-8 -*-

# Copyright 2026 Claas Lorenz <claas_lorenz@genua.de>

# This file is part of FaVe.

# FaVe is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

# FaVe is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with FaVe.  If not, see <https://www.gnu.org/licenses/>.

""" bench/campaigns/cell_table.py on a converged campaign (INCREMENTAL_PLAN.md
D17.11): every cell's head is a from-zero sample; samples that disagree are
shown, never resolved; a pair without a head shows how it stopped. """

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest

from bench.campaigns import cell_table


def _head(workload, engine, verdicts, load=1.0):
    return {'workload': workload, 'engine': engine, 'verdict_valid': True,
            'violations': sum(1 for v in verdicts.values() if v), 'checks': len(verdicts),
            'initial_verdicts': verdicts,
            'phases': {'t_load_s': load, 't_build_s': 2.0, 't_check_s': 0.5},
            'phase_memory': {'t_build_s': {'peak_mb': 100}, 't_check_s': {'peak_mb': 120}}}


class TestConvergedTable(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='ctab_')
        self.addCleanup(shutil.rmtree, self.dir, True)

    def _cell(self, name, cell, head=None, rep='rep01'):
        d = os.path.join(self.dir, 'cells', name, rep)
        os.makedirs(d)
        with open(os.path.join(d, 'cell.json'), 'w') as out:
            json.dump(cell, out)
        if head is not None:
            with open(os.path.join(d, 'head.json'), 'w') as out:
                json.dump(head, out)

    def _table(self, *flags):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cell_table.main([self.dir] + list(flags))
        return buf.getvalue()

    def test_samples_recorded_stops_and_disagreement(self):
        v = {'a': True, 'b': False}
        self._cell('A_wl_up_netplumber_s1', {'outcome': 'measured'},
                   _head('bench/wl_up', 'netplumber', v, load=1.0))
        self._cell('A_wl_up_netplumber_s2', {'outcome': 'did_not_finish'},
                   _head('bench/wl_up', 'netplumber', v, load=3.0))
        self._cell('A_wl_up_apkeep_s1', {'outcome': 'measured'},
                   _head('bench/wl_up', 'apkeep', v))
        self._cell('Z_wl_i2_apkeep', {'outcome': 'did_not_finish', 'limit_tripped': 'wall',
                                      'recorded': True, 'workload': 'bench/wl_i2/i2-json',
                                      'engine': 'apkeep'})
        self._cell('Z_wl_berkeley_k1_veriflow', {
            'outcome': 'did_not_finish', 'measured': {'limit_tripped': 'rss'},
            'argv': ['run.py', 'x/inputs/wl_berkeley_k1', '--engine', 'veriflow']})
        self._cell('A_wl_cloud_veriflow_s1', {'outcome': 'measured'},
                   _head('bench/wl_cloud', 'veriflow', {'a': True}))
        self._cell('A_wl_cloud_veriflow_s2', {'outcome': 'measured'},
                   _head('bench/wl_cloud', 'veriflow', {'a': False}))
        table = self._table()
        self.assertIn('1/2 (n=2)', table)           # NetPlumber, two samples
        self.assertIn('timeout (recorded)', table)
        self.assertIn('memory stop', table)
        self.assertIn('DISAGREE', table)
        timing = self._table('--timing')
        self.assertIn('load 2 s [1-3]', timing)     # the median of 1 and 3
        agreement = self._table('--agreement')
        self.assertIn('wl_up | BDD-APKeep, NetPlumber | agree on all 2 checks', agreement)

    def test_over_is_refused(self):
        self._cell('A_wl_up_netplumber_s1', {'outcome': 'measured'},
                   _head('bench/wl_up', 'netplumber', {'a': True}))
        with self.assertRaises(SystemExit):
            cell_table.main([self.dir, '--over', self.dir])


    def test_the_results_page_has_its_sections(self):
        from bench.campaigns import campaign_results
        v = {'a': True, 'b': False}
        self._cell('A_wl_up_netplumber_s1', {'outcome': 'measured'},
                   _head('bench/wl_up', 'netplumber', v))
        text = campaign_results.results(self.dir)
        for title in ('1. From zero: verdicts', "2. The engines' agreement",
                      '3. From zero: cost per phase', '5. The streams'):
            self.assertIn(title, text)
        self.assertIn('1/2 (n=1)', text)


class TestAgreementPerUpdate(unittest.TestCase):
    """ campaign_results' section 5b: each batch's changed verdicts equal
    across the engines that ran the same stream (O3.2), S4's streams compared
    by their records, a disagreement shown. """

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='agree_')
        self.addCleanup(shutil.rmtree, self.dir, True)

    def _stream_cell(self, name, engine, changed, stream='s2', seed=1, sha='s', records=None):
        d = os.path.join(self.dir, 'cells', name, 'rep01')
        os.makedirs(d)
        head = dict(_head('bench/wl_up', engine, {'a': True, 'b': False}),
                    stream=stream, batch=1, seed=seed, oracle=None,
                    footprint=[] if engine == 'netplumber' else ['witness', 'dead-ends'],
                    updates=len(changed), checks_sha256='c')
        if sha is not None:
            head['stream_sha256'] = sha
        with open(os.path.join(d, 'head.json'), 'w') as out:
            json.dump(head, out)
        with open(os.path.join(d, 'cell.json'), 'w') as out:
            json.dump({'outcome': 'measured'}, out)
        with open(os.path.join(d, 'updates.jsonl'), 'w') as out:
            for b, ch in enumerate(changed):
                out.write(json.dumps({'b': b, 'pos': b, 'changed': ch}) + '\n')
        with open(os.path.join(d, 'stream.jsonl'), 'w') as out:
            for pos, rec in enumerate(records or [{'op': 'del'}] * len(changed)):
                out.write(json.dumps(dict(rec, pos=pos)) + '\n')

    def _rows(self):
        from bench.campaigns import campaign_results
        return '\n'.join(campaign_results.agreement_rows(self.dir))

    def test_agreement_and_a_disagreement(self):
        flip = [['a', True, False]]
        self._stream_cell('A_wl_up_netplumber_s2', 'netplumber', [[], flip, []])
        self._stream_cell('A_wl_up_veriflow_s2', 'veriflow', [[], flip, []])
        self._stream_cell('A_wl_up_netplumber_s2_seed2', 'netplumber', [[], [], []], seed=2)
        rows = self._rows()
        self.assertIn('1 streams compared: 1 agree', rows)
        self.assertIn('| NetPlumber, VeriFlow-FR | 3 of 3/3 | agree |', rows)
        self._stream_cell('A_wl_up_apkeep_s2', 'apkeep', [[], [], []])
        rows = self._rows()
        self.assertIn('DISAGREE | 1 batches disagree, first at batch 1 (pos 1)', rows)

    def test_a_coarse_cell_is_compared_with_its_own_variant(self):
        self._stream_cell('A_wl_up_netplumber_s2', 'netplumber', [[], []])
        self._stream_cell('A_wl_up_veriflow_s2', 'veriflow', [[], []])
        self._stream_cell('D_wl_up_veriflow_s2_coarse', 'veriflow', [[], []])
        self._stream_cell('D_wl_up_apkeep_s2_coarse', 'apkeep', [[], []])
        for name in ('D_wl_up_veriflow_s2_coarse', 'D_wl_up_apkeep_s2_coarse'):
            path = os.path.join(self.dir, 'cells', name, 'rep01', 'head.json')
            with open(path) as handle:
                head = json.load(handle)
            head['footprint'] = []
            with open(path, 'w') as out:
                json.dump(head, out)
        rows = self._rows()
        self.assertIn('2 streams compared: 2 agree', rows)
        self.assertIn('| default | - | rep01 | NetPlumber, VeriFlow-FR |', rows)
        self.assertIn('| coarse | - | rep01 | BDD-APKeep, VeriFlow-FR |', rows)

    def test_s4_streams_by_their_records_over_the_common_prefix(self):
        edits = [{'op': 'insert', 'line': 3}, {'op': 'delete', 'line': 7}, {'op': 'insert', 'line': 1}]
        self._stream_cell('C_wl_up_netplumber_s4', 'netplumber', [[], [], []],
                          stream='s4', sha=None, records=edits)
        self._stream_cell('C_wl_up_apkeep_s4', 'apkeep', [[], []],
                          stream='s4', sha=None, records=edits[:2])
        self.assertIn('| 2 of 2/3 | agree |', self._rows())
        self._stream_cell('C_wl_up_veriflow_s4', 'veriflow', [[], []], stream='s4', sha=None,
                          records=[edits[0], {'op': 'modify', 'line': 7}])
        self.assertIn('not comparable | cells differ in their stream records (first 2)',
                      self._rows())

if __name__ == '__main__':
    unittest.main()
