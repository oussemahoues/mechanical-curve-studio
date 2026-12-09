# Synthetic practice fixtures

Both example images were generated from independently specified geometric control points, not copied, digitized, anonymized or rescaled from laboratory test reports. They are not material models or measured data. The images themselves are visibly labelled, and their digitized output records `source_kind: synthetic_practice_fixture`. The template-generated example also carries its separate illustrative provenance.

Recreate equivalent fixtures in a new directory:

```sh
python scripts/generate_practice_fixtures.py --out examples-generated
```

Image text rasterization can vary by installed fonts and library versions. The checked-in fixtures are the regression inputs. The script refuses to overwrite a nonempty destination.
