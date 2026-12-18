# Product previews

These French and Arabic images are screenshots of the actual Django application, captured with an isolated fixture database. The zones, observations and seasonal values are fictional and dated 1 December 2026. They are not customer data, live observations or generated UI illustrations.

The landing page labels them as examples. Dashboard, history and alert-preference screenshots reflect the current implementation; alert delivery still requires pilot configuration.

To regenerate and check the responsive landing page, run `.venv/Scripts/python.exe frontend/scripts/capture_product_previews.py` from the repository root. Requires Playwright and installed Chrome; uses local port 8768 and stores its isolated database and review screenshots in `.design-check/`.
