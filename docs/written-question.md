# If you had 3 more hours, what would you do for this task?

**1. Run it on Windows (about 2 hours).** This is the biggest open risk. I developed against the real Fakturama 2.2.1 on Linux, because I had no Windows machine, so the Microsoft UIA provider is written but has never run. I would:

- compare its tree with the Linux one, screen by screen. The likely differences are tabs, drop-down lists, dialogs and multi-line fields
- fix the differences in that one file
- save the Windows trees as test data, so later changes can be checked without a desktop
- measure how long reading a screen takes. UIA makes one call per property, so I expect to need its caching feature

**2. Handle images the rules cannot read (about 40 minutes).** Photos taken at an angle and unfamiliar layouts stop for manual review today. I would straighten the image first, then add a vision LLM as a fallback only. It would fill the same data structure and pass the same arithmetic checks, so a made-up amount would still be caught.

**3. Resume a stopped run (about 20 minutes).** A run that stops halfway leaves an unsaved Order open, and a person has to finish or close it. The report already records every completed step. I would use it to continue in the open Order after a person has resolved the question.

After that: reduce the run time, which is mostly spent confirming that each value arrived, and support a German user interface with a word list.
