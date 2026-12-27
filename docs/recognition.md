# Recognition checks for FindIt 0.2.0

These tests compare the new detector with [0.1.1](https://github.com/YevheniiKhapilin/FindIt/tree/af4a9c5) on the same input images on an Apple silicon Mac. All searches used the default minimum score of 25%. A location counts when a predicted box and a labeled box have intersection over union (IoU) of at least 0.50. The [individual results](recognition.csv) include misses, image IDs and counts of predictions. No test images are bundled.

## Facial features

The [PyTorch landmark tutorial](https://github.com/pytorch/tutorials/blob/main/beginner_source/data_loading_tutorial.py) provides 69 photos with 68 labeled points per face. Each reference box tightly encloses the landmark group for that feature. Each predicted box can match only once. The eye test counts each eye separately. We adjusted box padding on these images, so the results describe this sample.

| Target | Labeled features | Located in 0.1.1 | Located in 0.2.0 | Boxes returned in 0.2.0 |
| --- | ---: | ---: | ---: | ---: |
| Eye | 138 | 0 | 114 | 136 |
| Mouth | 69 | 1 | 66 | 68 |
| Nose | 69 | 0 | 67 | 68 |
| Eyebrow | 138 | 0 | 107 | 136 |

At 416 pixels the detector located 114 eyes and 66 mouths. At 512 pixels it located 110 eyes and 66 mouths. The table uses 640 pixels. Median detection time for a single face in these photos ranged from 8.7 to 12.2 ms for eyes and 9.7 to 18.8 ms for mouths, depending on resolution. Those times exclude capture, JPEG encoding, the network and drawing.

Landmark estimates can drift behind glasses, masks or hands. Side views and cropped faces may produce no result. There are no separate accuracy estimates for irises or chins.

## Objects and vehicles

[LVIS validation](https://www.lvisdataset.org/dataset) supplied 1,035 categories with usable annotations, covering 1,031 different search strings. For each category, the test picks the image with the largest annotated instance relative to the frame. The 1,035 probes use 970 different images. For 1,034 categories, another search uses a picture explicitly labeled as missing the target. A false alarm here means at least one match on that negative picture.

| Search set | Searches | 0.1.1 | 0.2.0 |
| --- | ---: | ---: | ---: |
| Categories located | 1,035 | 337 | 353 |
| False alarms on absent targets | 1,034 | 4 | 4 |
| Extra everyday examples located | 192 | 126 | 146 |
| Broad “vehicle” searches located | 80 | 9 | 68 |

The extra set uses separate images in ascending ID order, with up to ten per category and a labeled box covering more than 2.5% of the frame. “Vehicle” reuses 80 of those images. It must match the annotated vehicle type in each picture. On the additional examples, “box” rose from 0 to 5 of 10, “car” from 7 to 9 and “truck” from 3 to 6. Both pen examples were missed. These small groups are useful for catching regressions. They cannot establish accuracy for all boxes, pens or vehicles.

Each object probe uses a single JPEG with a 640-pixel long edge at quality 78. When the parser flags an unsupported detail, the test retries the literal name. A positive image needs one correct box. Extra incorrect boxes on the same image do not count against this measure. Family names may cover multiple labels. The results include development examples and depend on the platform and runtime. They do not measure live frame rate, every instance, or performance in an arbitrary room.

The four absent searches that still produced matches were “kitchen sink”, “mixer”, “runner” and “tomato”. For a separate regression check, the moving headphones sample produced zero green frames in a 60-frame mouse search. The [two mouse examples](testing.md) each produced 58 green frames out of 60. The first two frames are used to confirm the match.

## Everyday search names

We also tested the [short names](devices.csv) used in the search bar against the [first 0.2.0 candidate](https://github.com/YevheniiKhapilin/FindIt/tree/97eba6b). “Laptop” previously missed a direct proposal for “laptop computer”. “Headphones” now checks headset, headphone and earphone descriptions together. When regions overlap, ranking uses the requested object's score so a high score for a computer mouse on an earcup does not outweigh the full pair.

| Search | Photos | Earlier candidate | Final |
| --- | ---: | ---: | ---: |
| Headphones | 43 | 4 | 23 |
| Laptop | 40 | 16 | 32 |
| Phone | 12 | 7 | 10 |
| Monitor | 12 | 2 | 7 |
| Sunglasses | 12 | 4 | 9 |
| Camera | 12 | 3 | 4 |
| Keyboard | 12 | 10 | 10 |
| Mouse | 12 | 10 | 10 |
| Remote | 12 | 11 | 11 |

This focused set uses LVIS boxes over 0.1% of the image area. It includes the 40 largest earphone examples and three headset examples, 20 large and 20 middle-ranked laptops, and the 12 largest examples per other category. Some photos overlap the category checks. We used these examples to guide development. Small earbuds, partial objects and clutter remain difficult.

Across these 167 probes the number located went from 67 to 116. An additional 180 searches used 30 absent examples each for headphones, laptops, phones, monitors, cameras and sunglasses. The earlier candidate returned no boxes. The final candidate returned one phone match in an image labeled as missing a cellular phone.

## Drawings

An exploratory test used 15 subjects from [Health Icons](https://healthicons.org/how-to-use), in both filled and outline styles. The reference box comes from the nontransparent pixels. The search located 8 of 15 filled drawings and 5 of 15 outlines. Searching for each of the 14 other subjects returned no matches in 420 trials. These tests were used to refine the prompts. They cover simple drawings on white backgrounds only. They say nothing about medical images or hidden anatomy.

## Reproduce the checks

Prepare the [development environment](../README.md#development) and model files first. The benchmark scripts fetch public test data into the ignored directory `.build/bench`. The app itself makes no benchmark downloads.

```sh
python scripts/face_benchmark.py --check
python scripts/illustration_benchmark.py
python scripts/benchmark.py --download
python scripts/benchmark.py --subset jobs --output categories.csv
python scripts/benchmark.py --subset negative --output absent.csv
python scripts/benchmark.py --subset extra --output everyday.csv
python scripts/benchmark.py --subset vehicles --output vehicles.csv
python scripts/benchmark.py --subset tech --output devices.csv
python scripts/benchmark.py --subset techneg --output devices-absent.csv
```

Add `--resume` to continue an interrupted run with the same subset and output file. Use `--size 416` or `--size 512` with the face benchmark for smaller inputs. To try the browser test with a simulated face, set `FACE_SAMPLE` to a local JPEG of a single, fully visible face and run `node tests/camera.cjs`. The test expects two eyes and one mouth. It also checks camera cancellation, access errors, a disconnected track, frozen video and track release.

A simulated camera cannot reproduce autofocus, low light, changing exposure or actual driver behavior. Physical webcam and phone testing remain open.
