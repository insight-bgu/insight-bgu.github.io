# Updating the INSIGHT Lab website

This file is for anyone who updates the site, human or AI agent. Everything a routine update
needs is here.

## The five rules

1. **Content lives in `data/*.yml`.** Edit those files. Never edit `dist/` (it is generated)
   and do not put content into `templates/`.
2. **Build after every change:** `python build.py`. It checks the data first and refuses to
   build if something is wrong, naming the file and entry. Fix what it reports.
3. **Look at the result:** `python build.py --serve`, then open http://localhost:8000.
4. **Publish by pushing to `main`.** GitHub Actions rebuilds and deploys in about a minute.
5. **Only write what a source supports.** Take titles, authors, venues, dates and links from
   the paper page, the CV or the announcement. If you do not know the month, give the year.
   Never guess a link.

## Where things are

| To change | Edit |
| --- | --- |
| News | `data/news.yml` |
| Publications | `data/publications.yml` |
| People and alumni | `data/people.yml` |
| Research areas | `data/research.yml` |
| Questions on the About page | `data/faq.yml` |
| Supporting companies, funders, visit counting | `data/site.yml` (`backers`, `supporters`, `analytics`) |
| Workplace logos (badges) | `data/orgs.yml` + `assets/img/logos/` |
| Courses | `data/teaching.yml` |
| Open positions, how to apply | `data/join.yml` |
| Student projects | `data/projects.yml` |
| Photo carousel on the home page ("Lab life") | `data/gallery.yml`, pictures in `assets/img/gallery/` |
| Menu, external links, hero text, about text, contact, footer, logos | `data/site.yml` |
| Photos, paper thumbnails | `assets/img/people/`, `assets/img/pubs/` |
| Layout and wording of a page | `templates/pages/<page>/index.html` |
| Colours, type, spacing | `assets/css/site.css` (variables at the top; see "Dark theme" below) |
| Hours of the dark theme, the university logo in the header | `data/site.yml` (`night`, `institution`) |

Page addresses match the previous website (`/team/`, `/publications/`, `/news-events/`,
`/research-areas/`, `/courses-seminars/`, `/join-us/`, `/about-us/`, `/contact-us/`,
`/projects/proposed/`, `/projects/completed/`, `/accessibility-info/`). Keep them: other
sites link to them.

## Recipes

### Add a news item
Add it at the **top** of `data/news.yml`. The file is shown in file order, newest first.

```yaml
- date: "2027-01"          # 2027, "2027-01" or 2027-01-23
  text: >-
    [Paper title](https://arxiv.org/abs/XXXX.XXXXX) was accepted to ICLR 2027.
```

One or two plain sentences, past tense. Markdown links and `*italics*` work.

### Add a publication
Add an entry to `data/publications.yml`, at the top of its year.

```yaml
- id: short-unique-name            # lowercase, hyphens
  title: "Full Title of the Paper"
  authors: [A. Student, B. Coauthor, C. Baskin]   # paper order, written "C. Baskin"
  venue: ICLR 2027                 # the line shown on the site
  year: 2027
  type: conference                 # conference | journal | workshop | preprint | thesis | patent
  areas: [foundation-models]       # world-models, efficient-learning, safety, foundation-models, graphs; [] if none fits
  links: {arxiv: "https://arxiv.org/abs/XXXX.XXXXX", code: "https://github.com/..."}
  note: Oral                       # optional honour: Oral, Spotlight, Best Paper Award
  featured: true                   # optional: show under "Recent work" on the home page
  summary: >-                      # two or three plain sentences: what the paper does, one result
    What the problem is. What the paper does about it. One concrete result.
```

Link types: `paper`, `arxiv`, `pdf`, `openreview`, `project`, `code`, `data`, `model`,
`video`, `slides`, `poster`.

The home page shows every `featured` paper, newest first, three to a row. When you feature a
new one, consider removing the flag from an older one so that the rows stay full.

**This file is shared with Chaim Baskin's personal site.** After changing it, copy
`data/publications.yml` to the other repository unchanged. (`selected: true` is used there.)

### Recent work on the home page
The home page shows every publication marked `featured: true` (newest first) as picture cards.
Prof. Baskin's page shows the same papers under "Selected work", because both sites read the
same `data/publications.yml`: keep that file identical in the two repositories. To feature a
paper, set `featured: true` on it and make sure it has an `image`; nine cards fill three rows.

### Publication links and pictures
Every publication should have its `arxiv` link, a `code` link and a `project` link when they
exist, and a picture (`image`, shown beside the entry). One command gathers the material:

```
python3 scripts/fetch_pub_images.py --figures        # add --only <id>,<id> for a few papers
```

It installs what it needs on its first run (into `.venv-pubs/`, not committed), takes about ten
minutes for the whole list, can be stopped and restarted, and never replaces a link or picture
that is already set. It does two things:

- **Links.** It looks the title up on arXiv, then looks for a GitHub repository and a project
  page in the arXiv record, on the first page of the paper (as a link or as plain text), behind
  the code button of the project page, and in the repository's website field.
- **Figures.** It saves every figure of the main paper (not the appendix) in
  `pub-figures/<id>/`, with the captions in `figures.json`. When fewer than two figures are
  recognised it saves the pages themselves, so that a figure can be cut out by hand.

At the end it offers to publish: the link changes go to the current branch, the figures to a
side branch called `pub-figures` (they are many and most are not used, so they stay off `main`).

Then choose one picture per paper: the figure that shows the idea of the paper (a method
overview or a teaser) rather than a plot or a table, readable when small, wider than tall.
Save it as `assets/img/pubs/<id>.jpg` (at most 760 px wide) and set
`image: assets/img/pubs/<id>.jpg`. Copy `data/publications.yml` and `assets/img/pubs/` to the
other site's repository afterwards.

Without `--figures` the script picks a picture by itself for entries that have none (the
project page's preview image, otherwise the paper's first figure). That is only a stopgap.

### A preprint is accepted
Do not add a second entry. Edit the existing one: change `venue`, `year` and `type`, add
`note` if it is an oral or an award, keep the `id`. Then add a news item.

### Add a person
Add to `members` in `data/people.yml`. `group` is one of `staff`, `postdoc`, `phd`, `msc`.
The People page shows Principal investigator, then one section per group in the order of `groups` at the
top of the file (Staff comes first), then Alumni. A section with nobody in it is not shown.
Under the page title there is a row of shortcuts to the sections, with the number of people in
each; on phones and tablets it stays at the top of the screen while the page scrolls. It uses
the group's `short` name (`Ph.D.`, `M.Sc.`) so that all of them fit side by side on a phone:
give a new group a `short` name too. On a phone the cards become a plain list with a line
between entries, which makes the page about a fifth shorter; nothing is left out.

```yaml
  - name: First Last
    group: phd
    role: Ph.D. student, with Prof. Co Advisor     # one line under the name
    topic: What they work on, in one sentence.
    photo: assets/img/people/first-last.jpg        # optional; initials are shown without it
    links:                                         # all optional
      website: "https://..."
      scholar: "https://scholar.google.com/citations?user=..."
      github: "https://github.com/..."
      linkedin: "https://www.linkedin.com/in/..."
      x: "https://x.com/..."
      email: "mailto:name@post.bgu.ac.il"
```

Photos: square or portrait, face in the upper half, around 400 px wide, in `assets/img/people/`.
They are shown in a circle. Staff use the same entry with their job title as `role`
(for example `role: Lab Engineer`).
The counts on the home page ("12 Ph.D. students, ...") update by themselves.

### Someone graduates or leaves
Move them from `members` to the **top** of `alumni` in `data/people.yml`:

```yaml
  - name: First Last
    degree: Ph.D.                  # Ph.D. | M.Sc. | Postdoc | Visiting intern
    year: 2027
    thesis: Thesis title
    with: A. Coadvisor             # optional
    now: Research Scientist, Company     # optional
    url: "https://..."             # optional
```

Then add a news item.

### Add a course
Add to `courses` in `data/teaching.yml`. Only `title` and `terms` are required. A course that is
taught again gets a new entry in `terms`, not a second course.

### Add a photo to the carousel
The home page has a "Lab life" carousel for pictures from conferences, lab meetings and lab
events. Put the picture in `assets/img/gallery/` and add an entry at the top of `photos` in
`data/gallery.yml`:

```yaml
  - image: assets/img/gallery/2026-06-cvpr-poster.jpg
    alt: Four lab members standing beside their poster in the CVPR exhibition hall.
    caption: Presenting HERBench at CVPR 2026
    date: 2026-06            # optional: 2026, 2026-06 or 2026-06-14
    focus: "50% 30%"         # optional: what to keep when the photo is cropped to 3:2
```

Use landscape pictures at least 1400 px wide and under about 400 KB. `alt` says what is in the
picture; `caption` is the line under it. Only publish photos the people in them are happy to
see online, and crop out the faces of people who are not from the lab. The section is hidden
while `photos` is empty. One photo is shown as a single picture across the column; from two
photos on it becomes a carousel with buttons. `autoplay` in the same file is the
number of seconds per photo (0 turns auto-advance off).

### List a student project
Add to `proposed` or `completed` in `data/projects.yml` (fields are described in the file).

### Research areas
`data/research.yml` holds the lab's five research areas, each with two or three sub-topics:
`world-models` (World models), `efficient-learning` (Efficient models and algorithms), `safety`
(AI safety and robustness), `foundation-models` (Foundation models, whose first sub-topic is
large language models) and `graphs` (Graph neural networks). The order is the lab's special
focus: world models, efficiency, AI safety and large language models come first. The order in
the file is the order on the site, and the first area is shown larger on the home page. Keep
these rules:

- **"Efficient" means models and algorithms.** The lab does not develop hardware. Write about
  methods that need less compute, memory and data; when a text mentions hardware, it is the thing
  the method runs on.

- **Every paper gets the areas it fits** (one or more) in `data/publications.yml`. Use `[]` only
  when none of them fits.
- **World models stays narrow.** Tag a paper `world-models` only if it is about understanding
  video over time, memory, or generating video and scenes. Perception for robots or vehicles
  (radar, grasping, localisation, navigation) and generative modelling in general do not qualify
  by themselves; an untagged paper is better than a loosely tagged one.
- **Each sub-topic's `text` describes papers that are in the list.** When new papers shift what a
  sub-topic covers, update its text. Do not describe plans or work without a paper.

The `id` is what publications refer to, so if you rename one, rename it in
`data/publications.yml` too. The build tells you if they disagree.

### Header, logo and colours
The header is a navy band. Its top row has the wide INSIGHT logo on the left (`brand.logo` in
`data/site.yml`, the file `assets/img/insight-lab.png`) and the university's logo on the right,
linked to the university; the menu, the external links and the button for the dark theme are on
the row below. On a phone (up to 36rem wide) the header is two short rows, about a seventh of
the screen: the two logos side by side, then the menu as one row that scrolls sideways, with a
fade on the edge where there is more. It opens scrolled to the current page. For the logos to
share a row the phone shows `brand.logo_compact` (`assets/img/insight-lab-compact.png`): the
same lockup cut off after the word INSIGHT, without the three-line name beside it. If the
lockup changes, cut a new compact file from it. Do not let the menu wrap onto several rows
again; that is what made the header a third of a phone screen. The small square logo is
`assets/img/logos/insight.png`; the browser-tab icon is `favicon`. The lab's colours (navy
`#191e36`, orange `#f1823d`) are set in the `body.lab` rules near the top of
`assets/css/site.css`.

The university's logo is there because `institution.in_header` is true. Two files hold it:

- `assets/img/bgu.png` (`institution.logo`): the three-language logo, for light backgrounds.
- `assets/img/bgu-negative.png` (`institution.logo_negative`): the same logo with white
  lettering, for the navy header and for the dark theme. This is the "negative" form shown in
  the university's Brand Guidelines (page 15). It was made from `bgu.png` by turning the
  lettering white; the orange symbol is untouched. If the university gives you its own negative
  file, use that one.

The Brand Guidelines (linked from the university's "Graphic Materials and Standards" page) set
the rules the header follows: the symbol and the lettering stay together, the colours are not
changed, the logo is at least 160 pixels wide on a screen, and it keeps a clear space of half
the symbol's height on every side. Keep to them when changing the header.

### Change a logo
The lab logo, its icon and the university logo are files in `assets/img/`, named in
`data/site.yml` under `brand.mark`, `footer.logo` and `institution.logo`. Replace the file or
point to a new one.

### Change the menu or an external link
`data/site.yml`: `nav` is the main menu, `nav_external` the links that leave the site
(GitHub, Hugging Face), `footer.columns` the footer links. The contact address everywhere on
the site is `contact.email` in the same file.

## Dark theme

The pages turn dark in the evening and at night, so that they do not glare. `night` in
`data/site.yml` sets the hours (`{from: 19, until: 7}`, on the visitor's own clock). The pages are
also dark for visitors whose device asks for dark pages, and the button at the top of every page
switches by hand; that choice is kept for twelve hours, then the clock decides again. Delete the
`night` block to keep the site light at all hours.

- **Only colours change.** The dark colours are the block headed "dark theme" in
  `assets/css/site.css`; they override the variables at the top of the file.
- **Never write a fixed colour for text or a background** in a template or a new rule. Use the
  variables: `--paper` and `--wash` for surfaces, `--ink` and `--ink-soft` for text, `--link`,
  `--rule` and `--edge` for lines, `--field` inside a form control, `--on-ink` for text on an
  ink-coloured button, `--on-signal` for text on the signal colour, `--plate` for the white card
  behind a figure or a logo. A fixed colour looks right in one theme and breaks in the other.
- **The picture on the home page** is drawn again in the dark tones: `mosaic.tones_dark` in
  `data/site.yml`, as many colours as `mosaic.tones`, from the page's background to the lightest.
- **Figures and logos stay as they are.** They are drawn for white paper, so in the dark theme
  they sit on a white card that is dimmed a little. No second version of a picture is needed.
- After changing a colour, build and run `python scripts/check_accessibility.py`: it tests the
  contrast of every page in both themes.

## Supported by, badges, visit counting

- **Companies that support the lab** (`backers` in `data/site.yml`; none are listed at present,
  and the section is hidden while the list and `supporters` are both empty): a company from
  `data/orgs.yml` and one sentence, shown with its logo under "Supported by" on the home page and
  as a sentence on About. The sentence is about the lab: the company supports the lab's
  research. Do not present it as a collaboration, and keep a person's own job at the company
  on that person's card (role and badge in `data/people.yml`), out of this sentence. Write
  only what is true today, and do not list a company here unless it supports the lab.
- **Supporters** (`supporters`): the bodies that fund the lab, when the lab wants them listed.
  None are listed at present. An entry has the official English `name`, a `url` and, when there
  is one, the funder's own `logo` (a file in `assets/img/logos/`; `dark: true` for a white logo).
  With entries in the list the home page shows them under "Supported by" too, About gains a
  sentence, and `llms.txt` and the structured data list them. A
  question in `data/faq.yml` marked `needs: supporters` appears only while they are shown, and
  `show_supporters: false` hides everything without deleting the list. Add or show a funder only
  when the lab asks for it.
- **Badges** (`badges: [acme]` on a person in `data/people.yml`; none are in use at present): a small logo of another
  workplace next to the role. The logo is `assets/img/logos/<id>.png`; the id is in `data/orgs.yml`.
- **Profile links**: `alphaxiv` joins `website`, `scholar` and the others under `links`. A
  profile address has the form `https://www.alphaxiv.org/@first-last`; open it and check that the
  papers are this person's before adding it.
- **Visit counting** (`analytics` in `data/site.yml`): the GoatCounter code. Empty means nothing
  is counted. With a code, every page view is counted without cookies, clicks on paper links are
  counted as events (`paper-link/<kind>/<paper id>`), and the Accessibility page gains a short
  privacy note.

## Addresses

Never write the address of this site or of Prof. Baskin's site into `data/` or a template.
Links inside the site are relative (`team/`, `publications/himu/`). A link to Prof. Baskin's
site is written `{chaim}/...`; the build fills in the address from `sites` in `data/site.yml`.
This site's own address comes from GitHub Pages when the site is published, so both keep working
when the repositories move to another owner or to their own domains (see "Publishing" in the
README).

Every address is https. Links in `data/` are written with `https://`; the build stops on a
plain `http://` link and names it. `sites.chaim.domain` in `data/site.yml` makes links to
Prof. Baskin's site go straight to its https address. A visitor who arrives on this site over http
is moved to https by one line at the top of `templates/base.html`, and canonical links and the
sitemap always say https (`url` in `data/site.yml`).

## Accessibility

The site has an accessibility statement (`accessibility-info/`, wording in
`templates/_accessibility.html`, facts under `accessibility` in `data/site.yml`). It says the
pages meet Israeli Standard 5568 at level AA (WCAG 2.0, plus the level AA criteria WCAG 2.1
added) and gives the day they were last checked. Keep it true:

- After changing a template, `assets/css/site.css` or `assets/js/site.js`, build and run
  `python scripts/check_accessibility.py`. It tests every page at desktop size and at 320 pixels
  wide, in the light and in the dark theme, and goes through the main pages with the keyboard. Fix what it reports. When it passes,
  set `accessibility.checked` and `accessibility.updated` to today's date.
- A picture that carries information needs `alt` text that says what it shows. A picture that
  only decorates gets `alt=""`. A portrait on a person's own page is described ("Portrait of
  ..."); in a list where the name stands next to it, it stays silent.
- A link says where it goes. Links that repeat for every paper or person already carry the
  title or name for screen readers; keep the `visually-hidden` span when editing those macros.
- Text needs a contrast of 4.5:1 against its background (3:1 for large text and for the outline
  of a form control). The grey hint inside an empty search field counts as text: its colour is
  set in `assets/css/site.css` (`::placeholder`), because the browser's own grey is too faint
  in the dark theme, and the check measures it. Do not remove the focus outline, and do not add anything that moves by
  itself without a pause button.
- Do not paste a third-party accessibility widget or any other outside script into the pages
  unless the lab asks for it.
- If something becomes inaccessible and cannot be fixed at once, say so under "Known
  limitations" in the statement, with the alternative.

## Search engines and AI assistants

The build writes everything they read, from the same data as the pages. Nothing to edit by hand:

- **A page per paper** (`publications/<id>/`) with authors, links, the picture, a BibTeX entry,
  related papers, and citation tags for Google Scholar. Template: `templates/pages/publications/_paper.html`.
- **A page per current member** (`team/<name>/`) with their papers. A paper is theirs when an
  author name matches (`G. Serussi` and `Gabriele Serussi`); for another spelling add
  `author_as: ["D. Ben-Ami"]` to the person in `data/people.yml`. Template: `templates/pages/team/_member.html`.
- **Structured data** (schema.org JSON-LD) on every page: the lab, its people, each paper, the
  courses, the questions on the About page. Lab-level facts (founding year, address, other
  names) are under `schema:` in `data/site.yml`.
- **`llms.txt` and `llms-full.txt`**: the site as plain text for AI assistants.
- **`sitemap.xml`**, **`robots.txt`**, a unique title and description for every page, the
  sharing picture (`social_image` in `data/site.yml`).

What you do keep up to date:

- **`summary` on a paper** (`data/publications.yml`): two or three plain sentences on what the
  paper does, in your own words, with one concrete result if there is one. It is shown as
  "In short" on the paper's page and is what search results and AI assistants quote. Write one
  for every new paper. `python scripts/fetch_pub_images.py --abstracts` adds the arXiv abstract
  (`abstract:`) to every paper that has an arXiv link. Abstracts keep arXiv's wording, LaTeX
  included; the build turns markup such as `\emph{...}`, `\url{...}` and `$6.8\times$` into plain
  text when it shows them. A macro only the authors defined (`\methodname`) has to be replaced by
  hand with the name it stands for.
- **`data/faq.yml`**: the questions on the About page. Each answer must be a fact the site also
  states elsewhere; change the answer when the fact changes.

**One rule: everything a search engine or an AI assistant reads here is also on the visible
page, in the same order.** No hidden text, no text written only for crawlers, no lists of
keywords, no instructions addressed to AI systems. Search engines penalise these, and this is
the lab's public face. If a paper or a person should be easier to find, improve what visitors
see: write the summary, add the project page and code links, add a news item.

## A periodic update, start to finish

1. Check Google Scholar, DBLP and arXiv for papers by lab members that are not in
   `data/publications.yml`. Add them, or update entries whose status changed.
2. Add news for acceptances, awards, talks, grants, arrivals and graduations.
   Add new photos from conferences and lab events to `data/gallery.yml`.
3. Check `data/people.yml` against who is in the lab now.
4. `python build.py`, look at the pages you touched, commit, push.
5. Copy `data/publications.yml` to the personal-site repository and push there too.

## Writing style

Sentence case. Plain statements, no superlatives. "was accepted to", not "we are thrilled".
Use people's names as they write them. Venue names as the community writes them (CVPR 2026).
