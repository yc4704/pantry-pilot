# Photo-assisted pantry entry

Photo recognition uses the standard BigModel API with `glm-4.6v-flash`. Text planning uses `glm-4.7-flash`. No local vision model is required, and there is no automatic paid-model fallback.

## Configuration

Create a standard model API key in the [BigModel console](https://open.bigmodel.cn/), then store the complete key as `ZHIPU_API_KEY` in local `.env` or the hosting platform's secret environment settings. Do not use only the key ID or a Coding Plan credential. Recreate the app container after changing `.env`.

## User flow

Select a JPEG, PNG or WebP image, request recognition, review the proposed catalog matches, correct mistakes and enter quantities. Unknown ingredients remain unselected. The model's output never supplies an authoritative weight.

In the mobile app, confirmed rows are saved to the pantry through the versioned pantry API. Scan cards are client-side and disappear on reload. The desktop entry flow updates the editable pantry draft and invalidates prior checks. Neither flow silently changes an approved meal plan.

## Input and error handling

The upload limit is 5 MB and 16 megapixels. The server resizes the longest edge to at most 1600 pixels and removes metadata before sending the image to BigModel. HEIC is not supported. The app does not persist uploaded images.

Authentication errors, provider failures and rate limits are shown to the user; manual entry remains available. A configured environment variable is not proof that the credential works. Tests with isolated objects establish connectivity only, not kitchen-photo accuracy. Hosted photo recognition remains unverified; see [VERIFICATION.md](../VERIFICATION.md) for dated results.
