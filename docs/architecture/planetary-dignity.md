# Classical planetary dignity

`GET /api/v1/charts/{snapshot_id}/dignity` derives a typed view from the owner’s verified, immutable sidereal placements. It returns `parashara-ch3-v1` with the snapshot ID and time certainty. The stored facts, identifiers and ciphertext stay unchanged. For explicit dignity requests the [Assistant](phase2/README.md) independently projects the same classification from the verified placement and binds it to the original fact ID. Approximate placements carry a conditional classification at the saved instant. A Moon-only window has no point dignity, and Rahu and Ketu are unsupported.

## Selected rules

The convention follows R. Santhanam’s English edition of *Brihat Parashara Hora Sastra*, volume 1, chapter 3, verses 49–55 and the accompanying natural-relationship table. Apply the explicit exaltation interval first, then opposite-sign debilitation, moolatrikona, own sign, and the stored planet’s natural relationship to the sign ruler. Do not substitute temporary or compound relationships. [Santhanam edition](https://www.horasad.com/download/ebooks/BRIHAT_PARASHARA_HORA_SHASTRA_1.pdf#page=39) · [Sanskrit verse cross-reference](https://enjoylearningsanskrit.com/scriptures/parashara/chapter-3/)

| Body | Exaltation | Moolatrikona |
| --- | --- | --- |
| Sun | Aries | Leo, 0° up to 20° |
| Moon | Taurus, 0° through 3° | Taurus, after 3° |
| Mars | Capricorn | Aries, 0° up to 12° |
| Mercury | Virgo, 0° through 15° | Virgo, after 15° up to 20° |
| Jupiter | Cancer | Sagittarius, 0° up to 10° |
| Venus | Pisces | Libra, 0° up to 15° |
| Saturn | Libra | Aquarius, 0° up to 20° |

Each sign is a half-open interval from 0° through values below 30°. At the Moon and Mercury exaltation peaks, the peak is assigned to exaltation and the next interval starts above it. Other moolatrikona upper edges are excluded and there the own-sign category applies. The rules classify the original stored sign and degree without rounding displayed values back into the calculation.

The implementation uses the edition’s table where commentaries differ in prose, including the Moon’s lack of natural enemies. Other traditions may use full-sign exaltation for the Moon or Mercury, or different node conventions. No strength scores or predictive claims follow from these labels. Focused tests compare sourced examples and interval boundaries. Independent practitioner review and broader astronomical reference testing remain separate.
