# Where the Pro material lives

This repository is public, so nothing that is sold as Pro belongs in it. Pro material lives in a
separate **private** repository, `twoshoelabs/chainsfromchina-pro`, set up on 1 Dec 2026.

On the working machine that repository is checked out as `pro/` inside this checkout. This
repository ignores the folder (`.gitignore`), and the code reads the files from there:

| file | read by |
|---|---|
| `pro/news.json` | `chain_atlas/news.py` (Pro half of the news ledger) |
| `pro/dossiers.json` | `chain_atlas/dossiers.py`, `dossier.py` |
| `pro/china_stores.json` | `chain_atlas/china_stores.py`, `alerts.py`, `verify.py`, `tier_export.py`, `register.py` |
| `pro/us_entry_models.json` | `chain_atlas/entry_models.py` |
| `pro/pro_landing.json` | `chain_atlas/pro_landing.py` |
| `pro/apps.json` | `chain_atlas/apps.py` (US mobile-app presence) |
| `pro/closings.json` | `chain_atlas/closings.py`, `alerts.py`, `dossier.py`, `single_outlet.py` (the log of verified US closures and their evidence) |
| `pro/menus/` | menu boards with legible prices |

The JSON files other than `news.json` were in `manual/` of this repository until 1 Dec 2026.
Their earlier versions remain in this repository's history; the history was not rewritten.

## What a checkout without `pro/` does

A fresh clone of this repository, and any cloud routine that sees only this repository, has no
`pro/` folder. Every reader treats a missing file as empty, so the census, the map export and the
tests that do not need Pro data still run. Two things are thinner without it: the Pro commands print
nothing, and the public register export has no Worldwide column (the one public figure lifted from
`china_stores.json`, each chain's worldwide total).

## Backup

`scripts/backup_pro.sh` commits whatever changed in `pro/` and pushes it to the private repository.
`scripts/deploy.sh` calls it on every deploy, so the daily job backs the folder up twice a day. It
never fails a deploy.

## Setting up another machine

```
git clone https://github.com/twoshoelabs/chainsfromchina.git chain_atlas
git clone https://github.com/twoshoelabs/chainsfromchina-pro.git chain_atlas/pro
```
