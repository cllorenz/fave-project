# Runbook: the D16 indicative run

How to run the declared D16 run (`PROTOCOL.txt`, code `56130a2a`, declared
2026-11-27) on a vanilla machine, i.e., a fresh container of this yolobox.

The protocol was declared with records of this machine and this checkout,
i.e., the hashes of the built engines (`ARTIFACTS.txt`), the machine
(`MACHINE.txt`) and every input (`INPUTS.txt`). Hence, the faithful run is
this machine with this checkout. A container restart loses the system
packages and the installed `net_plumber`, while the repository with its build
outputs, `.venv` and the generated inputs remain.

## On this machine

**1. The declared state.**

```
cd /home/ubuntu/fave-project
git checkout ai && git status     # clean, at 35e0ca14 or later
```

The measured code is `56130a2a`. The commits after it change the protocol
and this runbook only.

**2. The system dependencies, without rebuilding.**

```
./test.sh doctor          # lists what is missing
./test.sh doctor --fix    # apt (sudo -E, through the proxy), pip, then the check again
```

`--fix` rebuilds only artifacts that are missing. If its plan names a jar,
`libnetplumber` or `libveriflow_fr`, stop: a rebuild changes the declared
hashes (see "On another machine").

**3. NetPlumber on PATH**, which the bridge cells need and a restart removes.

```
sudo make -C net_plumber/build install
```

**4. Pre-flight: artifacts and inputs as declared.**

```
cd fave
../.venv/bin/python3 bench/campaign_stamps.py check bench/campaigns/results_inc_dev_d16_fave_20261017
../.venv/bin/python3 bench/campaign_inputs.py check bench/campaigns/results_inc_dev_d16_fave_20261017
```

Both must report "unchanged". The integration tier is not run again: it
passed on `56130a2a`, and it would rewrite the grid's inputs.

**5. The run, detached.**

```
cd /home/ubuntu/fave-project/fave
nohup bash bench/campaigns/results_inc_dev_d16_fave_20261017/run.sh >/dev/null 2>&1 &
```

`tmux` or `screen` serve as well. Phase 1 is estimated at 6.5 to 9.5 days,
phases 2 (contention) and 3 (bridge) at about one more day.

**6. While it runs.**

- Progress: `tail bench/campaigns/results_inc_dev_d16_fave_20261017/run.log`,
  and the cells under `cells/`, `contention/` and `bridge/`.
- Nothing else heavy runs on the machine, and the tree stays untouched, i.e.,
  no edits, builds, checkouts or `git stash`.
- The Berkeley cells run alone by design, each with almost all of the
  memory. A saturated machine is expected then.

**7. After an interruption**, e.g., a crash or a container restart: steps 2
to 4 again, then step 5. `run.sh` resumes, i.e., every queue skips the cells
that have a result, and an interrupted cell runs again from its start.

**8. At the end.** `run.sh` checks the artifacts and inputs a last time, and
`run.log` ends with `artifacts rc=...`, `inputs rc=...` and `runner exit`.
Then, the results:

```
../.venv/bin/python3 bench/campaigns/campaign_results.py bench/campaigns/results_inc_dev_d16_fave_20261017 \
    --bridge bench/campaigns/results_inc_dev_d16_fave_20261017/bridge \
    --contention bench/campaigns/results_inc_dev_d16_fave_20261017/contention
```

This writes `RESULTS.md` here. `FINDINGS.md` scores the protocol's
predictions against the records.

## On another machine or a fresh clone

This deviates from the declared protocol and is noted as such before the run
starts. In addition to the steps above:

- The Python environment, before step 2, at the repository's root:
  `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
- `doctor --fix` builds every engine. The jars need Maven's proxy in
  `~/.m2/settings.xml`, since Maven ignores `http_proxy`.
- The new builds do not match the declared hashes. Hence, the integration
  tier runs first, which also generates the grid's inputs:
  `FAVE_JOBS=4 FAVE_JVM_XMX=8g FAVE_REQUIRE_BACKENDS=1 ./test.sh integration`.
  Then, `prepare.sh` (from `fave/`) writes `MACHINE.txt`, `ARTIFACTS.txt` and
  `INPUTS.txt` anew. The campaign log states that they were written after
  the declaration, on another machine.
- A machine with other than 62 GB of memory or 16 cores also invalidates the
  queue's memory budget (56,000 MB) and the pinning of four jobs to four
  cores each.
