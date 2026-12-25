# Product principles

What The Restaurant Report is for, and how to choose when two good options conflict. The method is in `README.md`, settled choices are in `docs/DECISIONS.md` and `docs/adr/`, and the words are in `GLOSSARY.md`.

Lines marked **(inferred)** were read from the code and history, not from anything the owner wrote. Owner: correct or delete them.

## Who it is for

Someone choosing one restaurant of one kind, such as an omakase counter or a pizzeria, who doesn't want to trust a single app's stars. Each list answers three questions:

1. Which are the best, once hype and thin reviews are discounted?
2. Which are the best for the money? (Omakase and Italian only: the other four lists have no price per person.)
3. How sure is this ranking?

## Principles

1. **A rating must belong to the restaurant.** Google sometimes answers with a different business. An untrusted match adds nothing to the score.
2. **Unknown is not zero, and not free.** No trusted rating means unrated and unranked. No known price means outside every price range.
3. **Say what was left out, on the row itself.** A withheld rating names its reason.
4. **A few raves don't beat a long record.** Google and Yelp ratings count at the low end of what their number of reviews supports.
5. **The headline needs two sources.** "Best value" goes to a place that more than one source backs, when there is one.
6. **A person's ruling beats a derived value.** Pins and closed marks set by hand always win, and each pin says why.
7. **Fail loudly.** A shared Google listing, a missing city or a missing search term is reported or stops the run. It never gets a default.
8. **Same inputs, same rankings.** Scoring is offline, and every input is committed.

## Owner's calls

Change these only when the owner says so.

- The weights, the review-count method, the Google correction and the price formula.
- The 0.80 name-similarity bar for trusting a match.
- Removing a restaurant by hand, or ruling whether two rows are one place. The weekly import adds and drops pizza, ramen, bagel and dim sum rows by its own rules.
- Any refresh that calls Google Places, because it is billed.

## Out of scope

- Booking, reviews or accounts. **(inferred)**
- A combined "best restaurants" list. Each cuisine is ranked only against itself. **(inferred)**
- Offers and happy hours (NYC Deals), and the wide guide (NYC Eats). **(inferred)**
