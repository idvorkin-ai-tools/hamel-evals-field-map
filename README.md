# Hamel Husain, mapped

An unofficial map of the ideas on [Hamel Husain's YouTube channel](https://www.youtube.com/@hamelhusain7140): talks, course lessons, interviews, live streams and Shorts on evaluating and building LLM products. 1,139 distinct ideas, merged across videos, in twelve themes; every idea links to every moment it came up, newest first.

Live: https://idvorkin-ai-tools.github.io/hamel-evals-field-map/

- `index.html`: the spine (how to read it, the ten most-repeated ideas, themes, a timeline by month first said, every source video).
- `themes/<theme>.html`: an explainer of the theme, then its full idea catalog.
- `build.py --data <catalog dir> --prose _prose`: regenerates the spine, the catalogs and the `nav.js` page list from the idea catalog (`ideas.json`, `meta.json`) and the explainer fragment per theme in `_prose/` (underscore: Jekyll leaves it off the site). `not_solo.txt` lists guest-less videos where someone else speaks, so nothing there is credited to Hamel by name. Pages are generated; edit the inputs, not the HTML.

The idea summaries are machine-written paraphrases of auto-captions, not quotes. Speakers are named only where the video's title, description or guest list backs it. Not affiliated with Hamel Husain.
