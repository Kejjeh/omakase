# Design principles

How the dashboards should look and behave. What they are for is in `docs/PRODUCT.md`; how data reaches them is in `docs/ARCHITECTURE.md`.

Lines marked **(inferred)** were read from the pages and their code, not from anything the owner wrote. Owner: correct or delete them.

## Principles

1. **The table is the report.** The chart, the map and the other sites' badges are extras. Each can fail, and the full list still shows.
2. **Show the parts beside the whole.** Every row has each source's rating next to the blend, and which sources counted.
3. **Doubt is visible.** Unrated, withheld, unverified, closed and temporarily closed each have their own label. None of them looks like a normal row.
4. **An empty result explains itself.** It says nothing matched and which filter to loosen.
5. **A missing value sorts last, both ways.**
6. **A headline says what it covers.** An average over 6 of 7 rows says "over 6 of 7 rated".
7. **A followed link shows that one restaurant,** whatever the filters say, with a way back to the full list.
8. **It reads like a printed report,** not an app: a masthead, quiet colours, small capitals for labels. **(inferred)**

## Always

- The six dashboards look and work alike. A fix to one is checked against the other five. **(inferred)**
- Every column sorts by mouse and by keyboard, and says its order to a screen reader.
- Light and dark both work. The choice is remembered, and so are the map choices, across every list.
- Colours come from the variables at the top of each page, in the chart too. Map popups and award badges keep fixed colours.
- The date on the page says when the Google ratings behind the list were read. It comes from the rows, never from the day of a deploy or a typed month.
- OpenStreetMap's credit stays on the map.
- No framework and no build step. Pages need `http://`, not `file://`.
- Shared copies stay identical to nyc-deals': `docs/family.js`, `docs/google-map.html`, `docs/google-map.js`, `docs/subway.json` and `docs/vendor/`.
