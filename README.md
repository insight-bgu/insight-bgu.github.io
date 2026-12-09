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

## Put it on GitHub Pages

This folder is the content of `GabrieleSerussi/insight-bgu.github.io`.

1. Push it to the `main` branch of that repository.
2. In the repository: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
   GitHub Pages works for private repositories only on a paid plan (GitHub Pro or higher); on the
   free plan the repository has to be public first.
3. Push again, or run the workflow by hand from the **Actions** tab. The workflow in
   `.github/workflows/deploy.yml` builds and deploys.

Because the repository is not named `<owner>.github.io`, GitHub serves it as a project site at
https://gabrieleserussi.github.io/insight-bgu.github.io/. That address is set as `url` in
`data/site.yml`. All links inside the site are relative, so the site works at any address.

## Move insight.bgu.ac.il to this site

1. The students' photos are already copied into `assets/img/people/`, so nothing on this site
   loads from the old WordPress site. (`python scripts/localize_images.py` copies in any image
   that is still given as a web address in the data files; it has nothing to do at present.)
2. In `data/site.yml` set `url: https://insight.bgu.ac.il` and uncomment `cname: insight.bgu.ac.il`.
3. The links to Chaim Baskin's site point at its GitHub Pages address for now. When that site
   moves too, replace `https://gabrieleserussi.github.io/chaimbaskin.github.io` with
   `https://chaimbaskin.bgu.ac.il` in `data/` (and the lab's GitHub Pages address in the
   personal-site repository with `https://insight.bgu.ac.il`).
4. Ask BGU IT to point `insight.bgu.ac.il` at `gabrieleserussi.github.io` (a DNS CNAME record),
   then add the domain under **Settings → Pages → Custom domain** and tick **Enforce HTTPS**.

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
