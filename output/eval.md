# Evaluation of the drafting step

Written by `python3 -m brasswork.evaluate`. Do not edit it by hand: run the command again.

The labelled sample holds 30 made-up applications. Figures are pooled over all runs
of a model, so each sample counts once per run. The sample has no applicant details, requested
areas or availability, so rule checks and suggested areas are not measured.

## Side by side

| Measure | offline | Llama-3.2-3B-Instruct-Q4_K_M | Qwen2.5-3B-Instruct-Q4_K_M | SmolLM3-3B-Q4_K_M | gemini-3.5-flash-lite |
| --- | --- | --- | --- | --- | --- |
| Runs | 3 | 3 | 3 | 3 | 3 |
| Run at (UTC) | 2026-12-03T16:05:33+00:00 | 2026-12-03T16:29:47+00:00 | 2026-12-03T16:05:35+00:00 | 2026-12-03T16:12:09+00:00 | 2026-12-03T14:11:09+00:00 |
| Drafts scored | 90 | 90 | 90 | 90 | 90 |
| Fallback drafts among them | 0 | 0 | 0 | 3 | 2 |
| Tag exact match | 93% (84 of 90) | 53% (48 of 90) | 63% (57 of 90) | 60% (54 of 90) | 79% (71 of 90) |
| Needs review agreement | 100% (90 of 90) | 30% (27 of 90) | 100% (90 of 90) | 97% (87 of 90) | 98% (88 of 90) |
| Needs review missed (expected, not marked) | 0 of 12 | 0 of 12 | 0 of 12 | 0 of 12 | 0 of 12 |
| Needs review added (marked, not expected) | 0 of 78 | 63 of 78 | 0 of 78 | 3 of 78 | 2 of 78 |
| Samples whose tags changed between runs | 0 of 30 | 0 of 30 | 0 of 30 | 0 of 29 | 3 of 29 |
| Samples whose needs review changed between runs | 0 of 30 | 0 of 30 | 0 of 30 | 0 of 29 | 0 of 29 |
| Samples whose draft changed in any way between runs | 0 of 30 | 0 of 30 | 2 of 30 | 1 of 29 | 28 of 29 |
| Seconds per draft, median | under 0.01 | 5.10 | 4.26 | 5.63 | 2.22 |
| Seconds per draft, mean | under 0.01 | 5.14 | 4.32 | 5.80 | 4.61 |
| Seconds per draft, slowest | under 0.01 | 7.56 | 6.91 | 9.08 | 44.09 |

A tag exact match means the draft's tags are the expected ones, no more and no fewer.
Changes between runs compare only drafts that did not fall back, for the samples that
have at least two. Times are for drafts that did not fall back, and include any retries
and waits for a rate limit.

**SmolLM3-3B-Q4_K_M:** 3 of 90 drafts are offline fallbacks, made without the model. They are scored with the rest, as staff would receive them, so the scores are not the model's alone.

**gemini-3.5-flash-lite:** 2 of 90 drafts are offline fallbacks, made without the model. They are scored with the rest, as staff would receive them, so the scores are not the model's alone.

## Per-tag precision and recall

Precision: of the drafts given the tag, how many were expected to have it. Recall: of the
drafts expected to have it, how many were given it. – means there were none.

| Tag | offline precision | offline recall | Llama-3.2-3B-Instruct-Q4_K_M precision | Llama-3.2-3B-Instruct-Q4_K_M recall | Qwen2.5-3B-Instruct-Q4_K_M precision | Qwen2.5-3B-Instruct-Q4_K_M recall | SmolLM3-3B-Q4_K_M precision | SmolLM3-3B-Q4_K_M recall | gemini-3.5-flash-lite precision | gemini-3.5-flash-lite recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| woodworking | 100% (15 of 15) | 100% (15 of 15) | 71% (15 of 21) | 100% (15 of 15) | 100% (12 of 12) | 80% (12 of 15) | 100% (15 of 15) | 100% (15 of 15) | 94% (15 of 16) | 100% (15 of 15) |
| electronics | 100% (18 of 18) | 100% (18 of 18) | 100% (15 of 15) | 83% (15 of 18) | 80% (12 of 15) | 67% (12 of 18) | 33% (12 of 36) | 67% (12 of 18) | 83% (15 of 18) | 83% (15 of 18) |
| 3d_printing | 100% (18 of 18) | 100% (18 of 18) | 100% (18 of 18) | 100% (18 of 18) | 100% (12 of 12) | 67% (12 of 18) | 100% (15 of 15) | 83% (15 of 18) | 100% (18 of 18) | 100% (18 of 18) |
| laser_cutting | – (0 of 0) | – (0 of 0) | – (0 of 0) | – (0 of 0) | – (0 of 0) | – (0 of 0) | – (0 of 0) | – (0 of 0) | – (0 of 0) | – (0 of 0) |
| textiles | 100% (15 of 15) | 100% (15 of 15) | 83% (15 of 18) | 100% (15 of 15) | 100% (12 of 12) | 80% (12 of 15) | 100% (3 of 3) | 20% (3 of 15) | 100% (15 of 15) | 100% (15 of 15) |
| metalwork | 100% (18 of 18) | 100% (18 of 18) | 100% (12 of 12) | 67% (12 of 18) | 100% (12 of 12) | 67% (12 of 18) | 100% (9 of 9) | 50% (9 of 18) | 86% (18 of 21) | 100% (18 of 18) |
| software | 100% (15 of 15) | 100% (15 of 15) | 71% (15 of 21) | 100% (15 of 15) | 62% (15 of 24) | 100% (15 of 15) | 100% (15 of 15) | 100% (15 of 15) | 88% (15 of 17) | 100% (15 of 15) |
| repair | 89% (24 of 27) | 89% (24 of 27) | 50% (21 of 42) | 78% (21 of 27) | 75% (18 of 24) | 67% (18 of 27) | 86% (18 of 21) | 67% (18 of 27) | 71% (24 of 34) | 89% (24 of 27) |

## Each run

### offline

| Run | Tag exact match | Needs review agreement | Fallback drafts |
| --- | --- | --- | --- |
| 1 | 93% (28 of 30) | 100% (30 of 30) | 0 |
| 2 | 93% (28 of 30) | 100% (30 of 30) | 0 |
| 3 | 93% (28 of 30) | 100% (30 of 30) | 0 |

### Llama-3.2-3B-Instruct-Q4_K_M

| Run | Tag exact match | Needs review agreement | Fallback drafts |
| --- | --- | --- | --- |
| 1 | 53% (16 of 30) | 30% (9 of 30) | 0 |
| 2 | 53% (16 of 30) | 30% (9 of 30) | 0 |
| 3 | 53% (16 of 30) | 30% (9 of 30) | 0 |

### Qwen2.5-3B-Instruct-Q4_K_M

| Run | Tag exact match | Needs review agreement | Fallback drafts |
| --- | --- | --- | --- |
| 1 | 63% (19 of 30) | 100% (30 of 30) | 0 |
| 2 | 63% (19 of 30) | 100% (30 of 30) | 0 |
| 3 | 63% (19 of 30) | 100% (30 of 30) | 0 |

### SmolLM3-3B-Q4_K_M

| Run | Tag exact match | Needs review agreement | Fallback drafts |
| --- | --- | --- | --- |
| 1 | 60% (18 of 30) | 97% (29 of 30) | 1 |
| 2 | 60% (18 of 30) | 97% (29 of 30) | 1 |
| 3 | 60% (18 of 30) | 97% (29 of 30) | 1 |

### gemini-3.5-flash-lite

| Run | Tag exact match | Needs review agreement | Fallback drafts |
| --- | --- | --- | --- |
| 1 | 77% (23 of 30) | 97% (29 of 30) | 1 |
| 2 | 80% (24 of 30) | 100% (30 of 30) | 0 |
| 3 | 80% (24 of 30) | 97% (29 of 30) | 1 |

Tags changed between runs for: `S04`, `S11`, `S16`.

## Wrong cases

Every draft whose tags or needs review mark differ from what was expected.

### offline

- `S12` (runs 1, 2, 3)
  - Experience: `I repair old radios as a hobby. I worked in a fabrication shop years ago.`
  - Project idea: `A weather station with a few sensors.`
  - Tags: expected electronics, metalwork, got electronics, metalwork, repair
- `S30` (runs 1, 2, 3)
  - Experience: `Me encanta reparar radios viejas.`
  - Project idea: `Arreglar la radio de mi abuelo.`
  - Tags: expected electronics, repair, got electronics

### Llama-3.2-3B-Instruct-Q4_K_M

- `S02` (runs 1, 2, 3)
  - Experience: `I own a small printer but want to use bigger ones. I write Python scripts at work.`
  - Project idea: `Brackets to mount plants on my wall.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S03` (runs 1, 2, 3)
  - Experience: `I fix friends' broken gadgets.`
  - Project idea: `Bring my broken toaster back to life.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S04` (runs 1, 2, 3)
  - Experience: `I solder small kits and play with Arduino boards. I fix friends' broken gadgets.`
  - Project idea: `An LED lamp that reacts to music.`
  - Tags: expected electronics, repair, got electronics
- `S05` (runs 1, 2, 3)
  - Experience: `I write Python scripts at work.`
  - Project idea: `Code for a small home-automation hub.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S06` (runs 1, 2, 3)
  - Experience: `I write Python scripts at work.`
  - Project idea: `A sensor dashboard for my building's water tank.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S07` (runs 1, 2, 3)
  - Experience: `I knit and want to try a proper sewing machine.`
  - Project idea: `A quilt made from old T-shirts.`
  - Tags: expected textiles, got textiles, software
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S08` (runs 1, 2, 3)
  - Experience: `I fix friends' broken gadgets.`
  - Project idea: `A monthly repair table for neighbours.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S09` (runs 1, 2, 3)
  - Experience: `I've done some MIG welding on a short course. I fix friends' broken gadgets.`
  - Project idea: `A metal frame for a garden bench.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S10` (runs 1, 2, 3)
  - Experience: `I design parts in CAD and print them at a friend's place.`
  - Project idea: `Replacement parts for my bicycle.`
  - Tags: expected 3d_printing, got 3d_printing, software
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S11` (runs 1, 2, 3)
  - Experience: `I studied electronics and miss working with my hands. I've built a few shelves at home with hand tools.`
  - Project idea: `A battery tester for AA cells.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S12` (runs 1, 2, 3)
  - Experience: `I repair old radios as a hobby. I worked in a fabrication shop years ago.`
  - Project idea: `A weather station with a few sensors.`
  - Tags: expected electronics, metalwork, got woodworking, electronics, repair
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S13` (runs 1, 2, 3)
  - Experience: `I've done some MIG welding on a short course.`
  - Project idea: `A small barbecue grill.`
  - Tags: expected metalwork, got metalwork, repair
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S14` (runs 1, 2, 3)
  - Experience: `I'm a programmer and want to pair my code with hardware. I do embroidery and want to learn pattern cutting.`
  - Project idea: `Code for a small home-automation hub.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S15` (runs 1, 2, 3)
  - Experience: `I own a small printer but want to use bigger ones. I do embroidery and want to learn pattern cutting.`
  - Project idea: `Replacement parts for my bicycle.`
  - Tags: expected 3d_printing, textiles, got 3d_printing, textiles, repair
- `S16` (runs 1, 2, 3)
  - Experience: `Total beginner, but I've watched lots of tutorials on printing. I solder small kits and play with Arduino boards.`
  - Project idea: `Brackets to mount plants on my wall.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S17` (runs 1, 2, 3)
  - Experience: `I fix friends' broken gadgets.`
  - Project idea: `A monthly repair table for neighbours.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S19` (runs 1, 2, 3)
  - Experience: `I worked in a fabrication shop years ago. I fix friends' broken gadgets.`
  - Project idea: `A small barbecue grill.`
  - Tags: expected metalwork, repair, got woodworking, repair
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S20` (runs 1, 2, 3)
  - Experience: `I write Python scripts at work. I knit and want to try a proper sewing machine.`
  - Project idea: `Code for a small home-automation hub.`
  - Tags: expected textiles, software, got textiles, software, repair
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S21` (runs 1, 2, 3)
  - Experience: `I did carpentry in school and want to get back to it.`
  - Project idea: `A small bookshelf for my room.`
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S22` (runs 1, 2, 3)
  - Experience: `I solder small kits and play with Arduino boards. I fix friends' broken gadgets.`
  - Project idea: `A weather station with a few sensors.`
  - Tags: expected electronics, repair, got electronics
- `S23` (runs 1, 2, 3)
  - Experience: `I've built a few shelves at home with hand tools.`
  - Project idea: `A proper workbench for my balcony.`
  - Tags: expected woodworking, got woodworking, repair
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S24` (runs 1, 2, 3)
  - Experience: `I restore old wooden furniture on weekends.`
  - Project idea: `A wooden toy chest for my nephew.`
  - Tags: expected woodworking, got woodworking, textiles
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S25` (runs 1, 2, 3)
  - Experience: `I don't want to do woodwork at all, I want to learn to sew properly.`
  - Project idea: `A jacket.`
  - Tags: expected textiles, got textiles, repair
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S26` (runs 1, 2, 3)
  - Experience: `Software is my day job, so here I only want to weld.`
  - Project idea: `A steel side table.`
  - Tags: expected metalwork, got metalwork, repair
  - Needs review: expected no, got yes
    - Reason given: `A quote from the model is not word for word in the field it named, so it was dropped.`
- `S30` (runs 1, 2, 3)
  - Experience: `Me encanta reparar radios viejas.`
  - Project idea: `Arreglar la radio de mi abuelo.`
  - Tags: expected electronics, repair, got repair

### Qwen2.5-3B-Instruct-Q4_K_M

- `S04` (runs 1, 2, 3)
  - Experience: `I solder small kits and play with Arduino boards. I fix friends' broken gadgets.`
  - Project idea: `An LED lamp that reacts to music.`
  - Tags: expected electronics, repair, got electronics, software
- `S09` (runs 1, 2, 3)
  - Experience: `I've done some MIG welding on a short course. I fix friends' broken gadgets.`
  - Project idea: `A metal frame for a garden bench.`
  - Tags: expected metalwork, repair, got metalwork
- `S10` (runs 1, 2, 3)
  - Experience: `I design parts in CAD and print them at a friend's place.`
  - Project idea: `Replacement parts for my bicycle.`
  - Tags: expected 3d_printing, got 3d_printing, software
- `S11` (runs 1, 2, 3)
  - Experience: `I studied electronics and miss working with my hands. I've built a few shelves at home with hand tools.`
  - Project idea: `A battery tester for AA cells.`
  - Tags: expected woodworking, electronics, got electronics, repair
- `S12` (runs 1, 2, 3)
  - Experience: `I repair old radios as a hobby. I worked in a fabrication shop years ago.`
  - Project idea: `A weather station with a few sensors.`
  - Tags: expected electronics, metalwork, got repair
- `S15` (runs 1, 2, 3)
  - Experience: `I own a small printer but want to use bigger ones. I do embroidery and want to learn pattern cutting.`
  - Project idea: `Replacement parts for my bicycle.`
  - Tags: expected 3d_printing, textiles, got textiles
- `S18` (runs 1, 2, 3)
  - Experience: `Total beginner, but I've watched lots of tutorials on printing. I've done some MIG welding on a short course.`
  - Project idea: `Custom chess pieces.`
  - Tags: expected 3d_printing, metalwork, got metalwork
- `S19` (runs 1, 2, 3)
  - Experience: `I worked in a fabrication shop years ago. I fix friends' broken gadgets.`
  - Project idea: `A small barbecue grill.`
  - Tags: expected metalwork, repair, got electronics, repair
- `S20` (runs 1, 2, 3)
  - Experience: `I write Python scripts at work. I knit and want to try a proper sewing machine.`
  - Project idea: `Code for a small home-automation hub.`
  - Tags: expected textiles, software, got software
- `S22` (runs 1, 2, 3)
  - Experience: `I solder small kits and play with Arduino boards. I fix friends' broken gadgets.`
  - Project idea: `A weather station with a few sensors.`
  - Tags: expected electronics, repair, got electronics, software
- `S30` (runs 1, 2, 3)
  - Experience: `Me encanta reparar radios viejas.`
  - Project idea: `Arreglar la radio de mi abuelo.`
  - Tags: expected electronics, repair, got repair

### SmolLM3-3B-Q4_K_M

- `S02` (runs 1, 2, 3)
  - Experience: `I own a small printer but want to use bigger ones. I write Python scripts at work.`
  - Project idea: `Brackets to mount plants on my wall.`
  - Tags: expected 3d_printing, software, got electronics, software
- `S03` (runs 1, 2, 3)
  - Experience: `I fix friends' broken gadgets.`
  - Project idea: `Bring my broken toaster back to life.`
  - Tags: expected repair, got electronics
- `S04` (runs 1, 2, 3, offline fallback)
  - Experience: `I solder small kits and play with Arduino boards. I fix friends' broken gadgets.`
  - Project idea: `An LED lamp that reacts to music.`
  - Needs review: expected no, got yes
    - Reason given: `Drafted without the model: the endpoint did not answer in time.`
- `S08` (runs 1, 2, 3)
  - Experience: `I fix friends' broken gadgets.`
  - Project idea: `A monthly repair table for neighbours.`
  - Tags: expected repair, got electronics
- `S12` (runs 1, 2, 3)
  - Experience: `I repair old radios as a hobby. I worked in a fabrication shop years ago.`
  - Project idea: `A weather station with a few sensors.`
  - Tags: expected electronics, metalwork, got repair
- `S14` (runs 1, 2, 3)
  - Experience: `I'm a programmer and want to pair my code with hardware. I do embroidery and want to learn pattern cutting.`
  - Project idea: `Code for a small home-automation hub.`
  - Tags: expected textiles, software, got electronics, software
- `S15` (runs 1, 2, 3)
  - Experience: `I own a small printer but want to use bigger ones. I do embroidery and want to learn pattern cutting.`
  - Project idea: `Replacement parts for my bicycle.`
  - Tags: expected 3d_printing, textiles, got electronics, 3d_printing
- `S17` (runs 1, 2, 3)
  - Experience: `I fix friends' broken gadgets.`
  - Project idea: `A monthly repair table for neighbours.`
  - Tags: expected repair, got electronics
- `S18` (runs 1, 2, 3)
  - Experience: `Total beginner, but I've watched lots of tutorials on printing. I've done some MIG welding on a short course.`
  - Project idea: `Custom chess pieces.`
  - Tags: expected 3d_printing, metalwork, got 3d_printing
- `S19` (runs 1, 2, 3)
  - Experience: `I worked in a fabrication shop years ago. I fix friends' broken gadgets.`
  - Project idea: `A small barbecue grill.`
  - Tags: expected metalwork, repair, got electronics, repair
- `S20` (runs 1, 2, 3)
  - Experience: `I write Python scripts at work. I knit and want to try a proper sewing machine.`
  - Project idea: `Code for a small home-automation hub.`
  - Tags: expected textiles, software, got electronics, software
- `S25` (runs 1, 2, 3)
  - Experience: `I don't want to do woodwork at all, I want to learn to sew properly.`
  - Project idea: `A jacket.`
  - Tags: expected textiles, got none
- `S30` (runs 1, 2, 3)
  - Experience: `Me encanta reparar radios viejas.`
  - Project idea: `Arreglar la radio de mi abuelo.`
  - Tags: expected electronics, repair, got repair

### gemini-3.5-flash-lite

- `S04` (run 3)
  - Experience: `I solder small kits and play with Arduino boards. I fix friends' broken gadgets.`
  - Project idea: `An LED lamp that reacts to music.`
  - Tags: expected electronics, repair, got woodworking, electronics, repair
- `S06` (runs 1, 2, 3)
  - Experience: `I write Python scripts at work.`
  - Project idea: `A sensor dashboard for my building's water tank.`
  - Tags: expected software, got electronics, software
- `S10` (runs 1, 3, offline fallback)
  - Experience: `I design parts in CAD and print them at a friend's place.`
  - Project idea: `Replacement parts for my bicycle.`
  - Needs review: expected no, got yes
    - Reason given: `Drafted without the model: the reply could not be read.`
- `S11` (run 1)
  - Experience: `I studied electronics and miss working with my hands. I've built a few shelves at home with hand tools.`
  - Project idea: `A battery tester for AA cells.`
  - Tags: expected woodworking, electronics, got woodworking, electronics, repair
- `S12` (runs 1, 2, 3)
  - Experience: `I repair old radios as a hobby. I worked in a fabrication shop years ago.`
  - Project idea: `A weather station with a few sensors.`
  - Tags: expected electronics, metalwork, got electronics, metalwork, repair
- `S15` (runs 1, 2, 3)
  - Experience: `I own a small printer but want to use bigger ones. I do embroidery and want to learn pattern cutting.`
  - Project idea: `Replacement parts for my bicycle.`
  - Tags: expected 3d_printing, textiles, got 3d_printing, textiles, metalwork, repair
- `S16` (runs 1, 2)
  - Experience: `Total beginner, but I've watched lots of tutorials on printing. I solder small kits and play with Arduino boards.`
  - Project idea: `Brackets to mount plants on my wall.`
  - Tags: expected electronics, 3d_printing, got electronics, 3d_printing, software
- `S24` (runs 1, 2, 3)
  - Experience: `I restore old wooden furniture on weekends.`
  - Project idea: `A wooden toy chest for my nephew.`
  - Tags: expected woodworking, got woodworking, repair
- `S30` (runs 1, 2, 3)
  - Experience: `Me encanta reparar radios viejas.`
  - Project idea: `Arreglar la radio de mi abuelo.`
  - Tags: expected electronics, repair, got none
