# 1789 puzzle workbench

Shared working on the French Island step of geocache GC2YQBW ("1789").

**Live page:** https://defectiveunit.github.io/geocache-1789/

The page at http://nightcaching.org/frenchisland/ contains the hidden comment:

```
<!-- Almost there. Now on to http://nightcaching.org/frenchisland/___ -->
```

- `index.html` is the page. It renders `data/state.json`.
- `data/state.json` lists the hypotheses, experiments and log. Experiments update it as they run.
- `experiments/` holds the scripts. `scan.py` is a polite 1 request/second scan of three-character names.
