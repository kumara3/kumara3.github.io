# kumara3.github.io — research website (Quarto)

Live at **https://kumara3.github.io** once set up.

## How it works

```
you edit .qmd files  →  git push  →  GitHub Actions runs `quarto render`
                                   →  HTML goes to the gh-pages branch
                                   →  GitHub Pages serves it at kumara3.github.io
```

## One-time setup (about 15 minutes)

1. **Install Quarto** on your computer: https://quarto.org/docs/get-started/
   (For pages with Python code you also need `pip install jupyter matplotlib pandas`.)
2. **Create the repo** on GitHub named exactly `kumara3.github.io` (public, empty).
3. **Push this folder:**
   ```bash
   cd kumara3.github.io
   git init -b main
   git add .
   git commit -m "Initial website"
   git remote add origin https://github.com/kumara3/kumara3.github.io.git
   git push -u origin main
   ```
4. **Create the gh-pages branch once** (Quarto does it for you):
   ```bash
   quarto publish gh-pages
   ```
   Answer `Y`. Your site is now live.
5. **Turn on automatic publishing:** on GitHub open
   *Settings → Pages* → Source: **Deploy from a branch** → Branch: **gh-pages** / root.
   From now on `.github/workflows/publish.yml` rebuilds the site on every push to `main`.

## Everyday updates

| To add…          | Do this                                                                   |
|------------------|---------------------------------------------------------------------------|
| A blog post      | Copy `blog/lora-explained/` to `blog/my-new-post/`, edit `index.qmd`      |
| A news item      | Copy any file in `news/`, change `title`, `date` and the text             |
| A project        | Copy `projects/glioma-spatial-niches/`, edit `index.qmd`, add its path to `projects/index.qmd` |
| A pipeline       | Copy `pipelines/vep-nextflow-annotation/`, edit `index.qmd`, add its path to `pipelines/index.qmd` |
| An AI/ML method  | Copy `ai-ml/lora-gpt2-spam/`, edit `index.qmd`, add its path to `ai-ml/index.qmd` |
| A code page      | Add a `.qmd` to that project's `code/` folder; it joins the Code library  |
| A Medium article | Add an entry to `blog/medium.yml`                                         |
| A paper          | Add one bullet to `publications.qmd`                                      |
| Your CV          | Replace `files/cv.pdf`                                                    |

Then:
```bash
quarto preview          # see it locally at http://localhost:XXXX (live reload)
git add . && git commit -m "New post" && git push    # live in ~2 min
```

Small text edits can even be made directly on github.com — no install needed.

## Pages with code (important)

Code chunks run **on your computer**, not on GitHub. `freeze: auto` in `_quarto.yml`
saves the results in `_freeze/`. So after editing a page that has code:

```bash
quarto render projects/my-project/index.qmd
git add _freeze projects && git commit -m "Update project" && git push
```

Always commit the `_freeze/` folder. Pages without code need nothing special.

## Where things live

```
_quarto.yml        site title, navbar, links, theme
styles.scss        colours, fonts, research-card styling
index.qmd          home page (bio + latest news + recent posts)
research.qmd       research overview cards
projects/          one folder per project
pipelines/         Scalable Pipeline tab, one folder per pipeline
ai-ml/             AI/ML Methods tab, one folder per method or paper
blog/              one folder per post
news/              one file per news item
publications.qmd   paper list
files/cv.pdf       your CV
```

## Optional: custom domain
Buy a domain, add it under *Settings → Pages → Custom domain*, and add a file named
`CNAME` containing the domain to the repo root.

## Publication project pages

Six publication pages live in `projects/<name>/index.qmd` and appear on the Projects page automatically.
Before publishing:

1. Run `bash download_figures.sh` from this folder to fetch the paper figures into each `projects/<name>/images/`.
   Three figures (Mettl3 Fig 4 and 6, IFI6 Fig 1) must be saved by hand; the script lists where.
2. The retina page links to its GitHub code. The other five have no public repository, so their Code buttons were removed.

## Showing news again

News is hidden while there is none. To bring it back: add a file to `news/`, then remove the `#` at the start of the
News lines in `_quarto.yml` and the `latest-news` lines in `index.qmd`, and the `<!--` and `-->` around "Latest news".

## Hidden template examples

`projects/scrna-pipeline`, `projects/spatial-multiomics`, `blog/louvain-vs-leiden` and `news/2026-10-example-paper.qmd`
are marked `draft: true`, so visitors don't see them. To show one, delete its `_metadata.yml` (or the `draft` line in the news item).

## Code pages

Pages in `projects/<name>/code/` show code without running it. To make a block run, change ```` ```python ```` to ```` ```{python} ````
(or `r` to `{r}`), then render the page on your computer and commit `_freeze/`.
