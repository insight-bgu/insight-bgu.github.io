# INSIGHT Lab website

The website of the INSIGHT Lab at Ben-Gurion University of the Negev. A static site: content in
YAML files, a small Python script that turns it into HTML, and a GitHub Actions workflow that
publishes it on GitHub Pages.

To update content (news, papers, people), read **[AGENTS.md](AGENTS.md)**.

## Run it locally

```
pip install -r requirements.txt
python build.py --serve        # builds into dist/ and serves http://localhost:8000
```

`python build.py --check` validates the data without building.

## Publishing

The repository publishes itself with GitHub Pages: every push to `main` runs
`.github/workflows/deploy.yml`, which builds the site and deploys it. Two settings have to be
right, once, in the repository on GitHub:

- **Settings → Pages → Build and deployment → Source: GitHub Actions** (not "Deploy from a
  branch", which would publish this README instead of the site).
- The repository is public, or its owner is on a paid plan.

To publish by hand: the **Actions** tab → Build and deploy → Run workflow.

### Addresses

Nothing in `data/` spells out the address of this site or of Prof. Baskin's site:

- **This site.** On GitHub the build asks GitHub Pages where the repository is served, so the
  address follows the repository when it moves to another owner or gets its own domain. `url` in
  `data/site.yml` is what a build on your own computer uses; keep it true and https.
- **The other site.** `sites` in `data/site.yml` gives its domain (`chaimbaskin.bgu.ac.il`), and links go
  to `https://` that domain. Without `domain` the build falls back to the GitHub Pages address
  of its repository (`chaimbaskin.github.io`) under the same owner as this one. In `data/`, links to it are
  written with the placeholder `{chaim}`.

All links inside the site are relative, so it works at any address.

### Moving the repository to another owner

Move this repository and `chaimbaskin.github.io` together (**Settings → General → Transfer**), keeping
their names. Then, in each: check that **Settings → Pages → Source** still says GitHub Actions,
and run the workflow once. Both sites come up at the new owner's address with every link right.
A repository named `<owner>.github.io` is served at `https://<owner>.github.io/`; any other at
`https://<owner>.github.io/<repository>/`.

### insight.bgu.ac.il

This site is served at `https://insight.bgu.ac.il`. Three things hold that up:

1. A DNS record at BGU IT: `insight.bgu.ac.il` is a **CNAME** for `<owner>.github.io`, where `<owner>` is
   the organisation that owns this repository (no repository name in it).
2. **Settings → Pages → Custom domain** in this repository says `insight.bgu.ac.il`, with **Enforce HTTPS**
   ticked (GitHub offers the tick once its certificate for the domain is ready, which can take
   up to an hour). From then on the github.io address forwards here. Only an owner or admin of
   the organisation sees these settings. To be safe, the owner can also verify the domain
   (the owner's **Settings → Pages → Add a domain**; it needs a TXT record from BGU IT), so
   that nobody else can claim the address.
3. In the repository `chaimbaskin.github.io`, `data/site.yml` has `domain: insight.bgu.ac.il` under `sites`, so its
   links come straight here. In this repository `url` is `https://insight.bgu.ac.il`.

If the address ever has to change: update the DNS record and the custom domain first, then
`url` here and `domain` in the other repository, and push both.

Page addresses are the same as on the old site, so existing links keep working. A few old
addresses that no longer have their own page are redirected (see `redirects` in `data/site.yml`).

## Getting found

The site is built to be read by search engines and AI assistants (see "Search engines and AI
assistants" in AGENTS.md). These steps are outside the repository and need a person:

1. **Make the site public.** Nothing is indexed while GitHub Pages is off.
2. **Move the bgu.ac.il address here** (section above). The old site holds the search ranking
   today; the same address with the new pages keeps it. `robots.txt` and `llms.txt` are only
   read at the root of a domain, so they start to count once the site has its own address.
3. **Google Search Console** (search.google.com/search-console): add the site, paste the
   verification code under `verification:` in `data/site.yml`, then submit `sitemap.xml`.
   Do the same in **Bing Webmaster Tools**; Bing's index is also what several AI assistants search.
4. **Point the profiles at the new address**: the lab's GitHub and Hugging Face organisations, X and LinkedIn pages, the School of ECE's page for the lab, and each member's own website (to their page under `team/`).
   Links from these pages are how search engines learn that the site is the official one.
5. **Abstracts.** `python scripts/fetch_pub_images.py --abstracts`, run in the lab repository, adds
   the arXiv abstract to every paper that lacks one (62 papers have one as of December 2026). Run
   it again after adding papers, then copy `data/publications.yml` to the other repository.
6. Check a page with Google's Rich Results Test and the Schema Markup Validator after launch.
7. **Count visits.** Sign up at goatcounter.com (free for a site like this; no cookies, so no
   consent banner), choose a code such as `insight-bgu`, and write it under `analytics:` in
   `data/site.yml`. The dashboard at `https://<code>.goatcounter.com` then shows pages, referring
   sites (including search engines and AI assistants) and which paper links people click.

## What is where

```
data/            content (YAML). The only place routine updates touch.
templates/       page layouts (Jinja2). base.html is the frame, pages/ mirrors the URLs.
assets/          stylesheet, script, fonts, images. Copied to the site as is.
scripts/         validate.py (data checks), seo.py (structured data, llms.txt, BibTeX, sitemap),
                 fetch_pub_images.py (links, pictures, abstracts), localize_images.py (copy remote images in)
build.py         data + templates -> dist/
dist/            the generated site. Not committed.
```

## Design notes

- Colours are a four-step tone scale plus one signal colour for honours. They are variables at
  the top of `assets/css/site.css`; the hero picture reads the same four tones from `data/site.yml`.
- The hero picture is generated: a smooth field drawn as a quadtree, with cells split only where
  the tone changes. Its shape is set under `mosaic` in `data/site.yml`. With scripts on, it
  refines around the pointer.
- Type is Bitter (headings) and Fira Sans (text), both under the SIL Open Font License and
  served from `assets/fonts/`, so the site makes no requests to other servers apart from the
  photos mentioned above.
- The lab logo (`assets/img/insight-lab.png`, with its icon as `assets/img/logos/insight.png`) and
  the university logo (`assets/img/bgu.png`) are set in `data/site.yml`: `brand.mark`,
  `footer.logo` and `institution.logo`.
- The pages work without JavaScript; scripts add the publication filters and the interactive hero.
