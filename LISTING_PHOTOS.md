# Listing photos: one ingestion path, zero extra fetches by default

The dashboard reads the existing Deals AR (Photos / Video) field. The Python
listing adapters now keep a direct, stable HTTPS photo URL if the authorized
provider supplies an explicit photo field on that property record. A live
Zillow connector sample (49 results) exposed addresses, details links and prices,
but **no photo fields in its structured payload**, despite widget imagery.
RentCast is not assumed to supply images. No guessed CDN URLs or invented photos.

If a broker/MLS/feed or authorized page-retrieval tool supplies listing HTML,
send the actual page as listing_photo_pages in the normal scan: exact address,
city, state, zip, source_url, observed_on and html. The parser accepts image
metadata from address-matched JSON-LD only, never a generic Open Graph image.
No automated page crawling, login workarounds, paid API calls or external image
service is added. Permission to reuse photo URLs must exist. Pages unavailable
or not containing matched metadata leave the photo blank.

Candidate plans now fill blank AR values even on financially protected existing
rows, and automatically include photos on newly inserted candidate rows.
Existing populated photo/media cells are preserved. Readback checks ID and URL.
The source URL, observation date and method appear in expected_photos and the
listing_photo_report. A display image is not a condition review or active-listing
confirmation; gallery inspection and publication requirements are unchanged.

For an initial batch, python photo_backfill.py input.json --out photo-plan.json
accepts canonical targets (id/address/city/state/zip/photo_value/owner_status/
availability/stage), normalized provider properties and already-retrieved pages
(see module docstring). No writes are performed. An authorized caller must
re-read IDs and blank AR cells, preserve existing media notes, apply only
approved photo updates and verify readback. Shadow scout continues to plan only.
No production activation or Apps Script redeployment is required to display
photos after an authorized AR-only update. Existing source photo URLs may fail
to hotlink; browser fallback remains in place.
