# Round B (round 3): requirement and Annex C examples on the test merge

Share of pixels (%) that differ clearly (a channel by more than 48). ours = the draft renderer on white, without the context layers. b1, b2 Opus; b3, b4 Sonnet; b5, b6 Haiku. Same model = the difference between the two runs of one model.

| case | example | panel | ours–b1 | ours–b2 | ours–b3 | ours–b4 | ours–b5 | ours–b6 | Opus | Sonnet | Haiku | max run–run |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| case-01 | 12-visualization-passes |  | 0.0 | 0.0 | 0.2 | 0.0 | 0.0 | 0.0 | 0.0 | 0.2 | 0.0 | 0.2 |
| case-02 | 13-feature-passes |  | 0.0 | 0.0 | 0.2 | 1.8 | 1.9 | 3.3 | 0.0 | 2.0 | 1.1 | 3.6 |
| case-03 | 14-coverage-rem |  | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| case-04 | requirements/core-nested | without the nested rule | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| case-05 | requirements/core-nested | nested in the forest rule | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| case-06 | requirements/core-nested | not nested | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| case-07 | requirements/vector-marker | marker: null | 0.0 | 0.0 | 0.1 | 0.0 | 0.1 | 0.1 | 0.0 | 0.0 | 0.0 | 0.0 |
| case-08 | requirements/vector-marker | a marker of two Dots | 0.0 | 0.0 | 0.1 | 0.0 | 0.1 | 0.1 | 0.0 | 0.0 | 0.0 | 0.0 |
| case-09 | requirements/coverage-color-map | two entries | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| case-10 | requirements/coverage-color-map | three entries | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| case-11 | requirements/coverage-color-map | five entries | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| case-12 | requirements/labels-line-curves | curvesWithLine: true | 2.4 | 1.8 | 2.8 | 1.6 | 2.8 | 1.9 | 1.7 | 1.9 | 2.2 | 2.9 |
| case-13 | requirements/labels-line-curves | curvesWithLine: false | 2.8 | 2.2 | 3.2 | 2.0 | 2.9 | 2.3 | 1.9 | 2.6 | 2.4 | 3.4 |
| case-14 | requirements/labels-line-alternate | alternate: false | 2.7 | 2.2 | 3.0 | 2.3 | 3.0 | 2.5 | 2.3 | 2.4 | 2.2 | 2.6 |
| case-15 | requirements/labels-line-alternate | alternate: true | 1.7 | 1.7 | 2.6 | 1.8 | 2.5 | 2.3 | 1.1 | 1.7 | 1.6 | 2.6 |
| case-16 | requirements/random-dot-fills-density | density: 0.1 | 7.1 | 7.0 | 7.1 | 7.1 | 7.3 | 7.2 | 7.2 | 7.0 | 0.1 | 7.2 |
| case-17 | requirements/random-dot-fills-density | density: 0.3 | 16.5 | 16.3 | 16.3 | 16.3 | 16.5 | 16.5 | 16.4 | 16.4 | 0.2 | 16.6 |
| case-18 | requirements/random-dot-fills-density | density: 0.6 | 18.7 | 18.6 | 18.6 | 18.8 | 19.0 | 19.2 | 18.7 | 18.8 | 0.3 | 18.9 |
| case-19 | requirements/stipple-fills-stipple | one pixel every 4 × 4 | 0.0 | 0.0 | 0.1 | 0.0 | 0.1 | 0.1 | 0.0 | 0.0 | 0.0 | 0.1 |
| case-20 | requirements/stipple-fills-stipple | checkerboard | 0.0 | 0.0 | 0.1 | 0.0 | 0.1 | 0.5 | 0.0 | 0.0 | 0.3 | 0.4 |
| case-21 | requirements/stipple-fills-stipple | diagonal lines | 0.0 | 0.0 | 0.1 | 0.0 | 0.1 | 0.3 | 0.0 | 0.0 | 0.1 | 0.2 |
