# Febro Development

The homepage of https://opsdev.febro.id. nginx serves `public/` straight from `/opt/dev/home/public`.

## Add a project

1. Put a picture (a screenshot works well) in `public/img/`.
2. Add an entry to `projects.json`:

   ```json
   {
     "slug": "timesheet",
     "name": "Timesheet",
     "url": "/timesheet/",
     "kind": "Work hours",
     "summary": "One or two sentences about what it does.",
     "image": "/img/timesheet.webp",
     "background": "#e8502a",
     "text": "#17212b"
   }
   ```

3. Run `python3 build.py`. It writes `public/index.html` and is live at once.

The project gets a card on the washing line, a section of its own and a line in the list at the bottom.
The line holds two cards on a phone and four on a desktop, then starts another one.

For a hand-made card or section, add `src/projects/<slug>.card.html` or `src/projects/<slug>.scene.html`.

## Logo

The top arm of the F carries on and becomes the D. `tools/build_logo.py` draws every logo file:
`public/img/febro-development-ink.svg`, `public/img/febro-development-white.svg` and `public/icon.svg`.
Colours: ink `#17212b`, red `#e8502a`, sky `#c9e0f6`.
