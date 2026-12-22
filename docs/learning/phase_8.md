# Phase 8: presenting the work honestly

## What you just built
The README, six charts and a report notebook. A script calculates every result in the README.

## The idea
A reader cannot check a number that was typed by hand. So `scripts/build_docs.py` calculates each
result from saved data and writes it into the README. If the data changes, the text changes too.

This matters in finance as well. A trader or risk manager must be able to say where a number comes
from and reproduce it.

## How it works
| File | Job |
|---|---|
| `src/vollab/report.py` | Runs the whole project once and collects the results |
| `src/vollab/plots.py` | Draws the charts |
| `scripts/build_docs.py` | Fills in the README |
| `notebooks/report.ipynb` | Shows the same results step by step |

The script downloads nothing. It uses the data saved when you last opened the website.
