# Competitive Intelligence & Market Gap Agent

Tell it who you are and who you're competing against, and it goes and
does the annoying research part for you reads the news, reads what
actual customers are saying in reviews, and comes back with a real
comparison. Not vibes. Not the model guessing. Every single claim in the
final report is tied to a quote that actually exists in a real source you
can go read yourself.

It's a [LangGraph](https://langchain-ai.github.io/langgraph/) pipeline
under the hood, with a FastAPI backend and a Streamlit front end so you
don't have to talk to it through curl unless you want to.

## What it's actually doing

One graph (`src/graph.py`), five stages. Here's the honest walkthrough,
not the marketing version:

**1. Intake** You type in a company name, a description, and a few
competitor names. That's genuinely all you have to do. The agent figures
out each competitor's real domain and a one-line description on its own,
using an LLM. But it doesn't just trust whatever the model says — every
proposed domain gets checked against actual DNS before it's allowed
downstream. This turned out to matter more than I expected. Early on,
just typing "AWS" with no context could resolve to some random unrelated
business that happens to share the acronym. Giving the model your
company's own description as context mostly fixed that (it now knows
"AWS" next to "cloud infrastructure" means Amazon, not a plumber), and
the DNS check catches whatever slips through anyway.

**2. Ingestion** Once the company list is locked, the agent goes and
gets fresh data for everyone: Google News RSS, and Trustpilot reviews
(through a real headless browser, because Trustpilot just says no to
plain HTTP requests). Every single run starts clean nothing gets
appended to old data, the files get overwritten completely, so you're
never accidentally looking at last week's scrape.

**3. Grounding and extraction** This is the part I care about most. The
LLM reads through everything and pulls out actual claims "support is
slow," "the pricing is confusing," whatever real people are saying —
each one tagged with a category and, critically, a word for word quote.
A couple of companies get bundled into each LLM call to save on requests.
But here's the important bit: once the model hands back its claims,
plain old boring deterministic code checks two things before any of it
gets trusted. Does the quote actually appear in the source it's supposedly
from? And does the claim's stated company actually match that source's
real company? That second check exists because bundling companies
together for efficiency creates a real chance the model mixes them up 
and I'd rather catch that quietly than publish a claim about the wrong
business.

**4. Dedup and clustering** If three sources all basically say the same
thing, that becomes one claim with three sources attached, not three
separate lines padding out the report. But when sources genuinely
disagree some people love the pricing, some hate it both sides stay,
clearly separate. Smoothing that over into one tidy sentence would just
be lying by omission. Separately, all the negative stuff gets grouped
into pain point themes, and each theme gets labeled as either one
company's specific weak spot or something that shows up everywhere 
which is honestly the more interesting finding, since that's your actual
opening to differentiate.

**5. Report** Takes everything that survived all of the above and
writes it out as a readable `competitive_brief.md` and a full
`evidence.json` with every claim, quote, and source laid bare for anyone
who wants to fact-check it. No LLM touches this step. By the time we're
here, everything's already been checked this part's just formatting.

## Getting it set up

```bash
git clone <your-repo-url>
cd competitive-intel-agent

python -m venv .venv
# Windows: .venv\Scripts\activate
# Mac/Linux: source .venv/bin/activate

pip install -e .
pip install seleniumbase==4.51.10
playwright install chromium
```

That `seleniumbase` line sitting on its own isn't a typo, and it's not
me being fussy it's the fix for a genuinely irritating discovery.
`seleniumbase` wants `websockets` 17 or newer. `streamlit` wants
`websockets` older than 17. Those two just cannot both be true at once
I checked, pip checked, there's no clever pin that makes this go away,
and streamlit doesn't have a newer release that relaxes it either. The
saving grace: streamlit runs completely fine on the newer websockets in
practice, whatever it claims to need on paper. So install `seleniumbase`
on its own, after everything else, and you land on a combination that
actually works. Just don't throw it into the same install as everything
else, or you'll get to have the exact argument with pip that I already
had on your behalf.

Everything else in `requirements.txt` is pinned to an exact version too,
for a much less dramatic reason — mixing loose ranges with tightly pinned
packages made pip sit there for ages trying every possible combination
before giving up entirely. Exact pins mean it just checks "is this already
here?" instead of solving a puzzle nobody asked for.

Then grab an API key:

```bash
cp .env.example .env
# add your GROQ_API_KEY - it's free: https://console.groq.com/keys
```

## Actually running it

Two terminals:

```bash
# Terminal 1
uvicorn api.api_main:app --reload

# Terminal 2
streamlit run frontend/frontend_app.py
```

Streamlit opens in your browser. Fill in your company, a paragraph on
what it does, and 3-4 competitors, hit **Run Analysis**, and then — I
mean this genuinely go make a coffee. A real run means live scraping
plus a handful of LLM calls, back to back. A minute or two isn't broken,
it's just doing real work.

Once it's done you get three tabs: a quick overview, the full report in
markdown, and the raw evidence JSON if you want to go verify something
yourself. Both files download too.

`sample_input.json` has one case right there — Notion against Asana, ClickUp, Coda, and Confluence, which
happens to line up almost exactly with the assignment's own suggested
example. Type it into the form.

## Running the tests

```bash
pytest tests/ -v
```

Nothing here touches the real world no live Groq calls, no browser
actually popping open so it finishes in a few seconds without eating
into your API quota.

`tests/test_required.py` is the honest minimum, three tests mapped
directly to what was actually asked for: handle a blocked source without
falling over, merge the same claim when it shows up in two places, and
keep genuinely disagreeing opinions separate instead of blending them
into mush. The other test files go deeper if you feel like poking at
more of the pipeline, but that one file stands on its own just fine.


## The questions the assignment actually asked

### How the agent ingests and processes each competitor's source, step by step

You give it a name, a description, and 3-4 competitors. The model
proposes a domain and a one liner for each one, leaning on your own
company's description so it doesn't get confused by short, ambiguous
names something that genuinely tripped it up once during development,
worth admitting rather than glossing over. Every domain it proposes gets
checked against real DNS before anything trusts it; anything that doesn't
resolve, or turns out to be a duplicate, gets flagged instead of quietly
used.

Once that list is settled, the pipeline scrapes fresh data for everyone —
Google News RSS, and Trustpilot through a real headless browser since it
blocks plain requests outright. Both sources write a complete file from
scratch every time, no appending, so nothing stale can quietly sneak into
a new run. That text gets loaded per company, trimmed to stay inside LLM
rate limits, and handed off to extraction.

### How claims and pain points are grounded in source evidence

Short version: the model proposes, and plain code not another model —
checks. Every claim comes with a quote and a source. Before it's trusted,
deterministic code verifies the quote genuinely shows up in that source's
real text (allowing a little wiggle room for wording), and separately
checks that the claim's stated company actually matches that source's
real company. That second check exists because of a deliberate tradeoff:
bundling a couple of companies per LLM call saves on rate limits, but it
also opens the door for the model to mix them up so instead of hoping
it won't, the code just checks.

Pain points get the same treatment one step further up. The model groups
similar complaints into themes, and then plain code counts how many
distinct companies each theme actually touches, to decide whether it's
one company's specific problem or something everyone in the space
struggles with. That's a fact arrived at by counting, not something the
model gets to just declare about itself.

### How LinkedIn's access restrictions were handled

Honestly, they weren't LinkedIn could have been done in the same way 
but due to time crunch and late implementation of the scraper on Trustpilot 
linkedin becmae impossible Trustpilottook its place as the second 
source instead. That's not a shortcut; it'sexactly what the assignment itself 
already expects, since LinkedInactively blocks automated access and doesn't offer
a public API for this kind of thing. The actual effort went into Trustpilot, 
and that turned into its own genuine fight (see below).

Worth being upfront about, too: Reddit the assignment's actual required
source became a much longer story than expected. Its public JSON
endpoints now trip bot detection for anything that isn't a real browser.
Its OAuth API needs manual approval under a newer policy, with no
self-serve path and no promised timeline. Public mirrors exist, but
they're stuck behind their own proof of work walls. Even self-hosting one
of those mirrors got turned away by Reddit's backend directly. Every one
of those was actually tried, one after another, not assumed to fail from
the start. In the end, the pipeline runs on News and Trustpilot, not
Reddit.

### One limitation

Groq's free tier caps out at 12000 tokens a minute, across your whole
account, not per request. Documents get trimmed and batched to keep any
single call well under that  but string together enough companies, or
catch Groq at a busy moment, and you can still hit a 429. The client
retries with backoff on its own, and every time that's happened during
development it's recovered fine. But "it's recovered every time so far"
and "it can't happen" are two very different promises, and I'd rather
only make the one that's actually true.

### One improvement, given more time

I'd go properly fix Trustpilot's search instead of just catching it when
it misbehaves. At one point during development, the scraper occasionally
landed on the wrong company's review page entirely not because the
selector was broken (it found the right page most of the time), but
because of a timing issue against a slower "semantic search" experiment
Trustpilot seems to be running. That's a genuinely scary bug to have in a
project built entirely around grounding, because a claim pulled from the
wrong company's reviews would look completely legitimate real quote,
real source, just attached to the wrong business. So now the scraper
double checks that the page it landed on actually mentions the company it
searched for, and just walks away if it doesn't. That keeps bad data out
of the report. But it also means a company that hits the race condition
just gets skipped now, instead of correctly scraped. A real fix waiting
on something more specific than a fixed pause would get that data back
instead of just throwing it away.