# 3D model library

The local search index includes 7,913 textured product models from [Amazon Berkeley Objects](https://amazon-berkeley-objects.s3.amazonaws.com/index.html). This includes size and color variants. The photos are catalog images. A photo may show a different variant or extra accessories.

1. Search for a description such as **green velvet**, **walnut coffee table** or **ceramic vase**. Combine terms with a category, or paste a product ID such as **B075X4N4S4**. Use the arrows to page through results, or type a page number.
2. Choose a card to inspect its dimensions, polygon count, largest texture width and file size. **Smallest file** helps on slow connections. **Largest texture** puts the 4K options first.
3. Choose **Copy credit** and keep it for your video description. Choose **Download** to fetch that object's original GLB. Continue placing it in the room. Models of light fixtures are geometry and materials. Add lighting separately.
4. Use **On device** to find saved models without fetching more photos. **Use model** opens the local copy. Keep model files with your project when moving machines.

The first time you browse a page, Embercut requests up to 12 small photos from Amazon S3, three at a time. Searches run locally. Only the selected GLB downloads. The library checks its published S3 object version, size and self-contained GLB structure before installing it under the user's Embercut data directory, in `Room models/ABO-<product ID>.glb`. The `Previews` subfolder stores replaceable JPEGs. Keep GLBs referenced by saved rooms. To restore a missing model, search its ID and download it again.

## Sharing work

Data, photographs and 3D models © Amazon.com. [Amazon Berkeley Objects](https://amazon-berkeley-objects.s3.amazonaws.com/index.html) is distributed under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). Include credit, the source, the license link and a note of changes when sharing. **Copy credit** provides a starting point for the selected item. Adjust the description for any further edits. For example, a video description could include the following line.

> 3D model B075X4N4S4 © Amazon.com, [Amazon Berkeley Objects](https://amazon-berkeley-objects.s3.amazonaws.com/index.html), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Arranged, scaled and rendered in Embercut.

Dataset, archive and benchmark credits go to Matthieu Guillaumin, Thomas Dideriksen, Kenan Deng, Himanshu Arora, Arnab Dhua, Xi (Brian) Zhang and Tomas Yago-Vicente at Amazon.com, and Jasmine Collins, Shubham Goel and Jitendra Malik at UC Berkeley. [Read the dataset paper](https://amazon-berkeley-objects.s3.amazonaws.com/static_html/ABO_CVPR2022.pdf).

## Index provenance

`room_catalog_data.csv.gz` is a filtered, reordered and condensed derivative of [product listings](https://amazon-berkeley-objects.s3.amazonaws.com/archives/abo-listings.tar), [model metadata](https://amazon-berkeley-objects.s3.amazonaws.com/3dmodels/metadata/3dmodels.csv.gz), [image metadata](https://amazon-berkeley-objects.s3.amazonaws.com/images/metadata/images.csv.gz) and the public S3 object listing under `3dmodels/original/`. The original GLBs and small JPEGs are served by Amazon.

The index joins records by model ID and main image ID. Of 7,953 source models it omits 18 without a catalog thumbnail, 16 over 96 MiB, four without textures and two with extreme dimensions. Titles prefer US English, then other English listings, then the available listing language. Repeated brand prefixes were shortened. Width, depth and height are mesh extents in millimeters, rounded from the source X, Z and Y meters. The index includes product variants, one row per model ID. Individual models can vary in quality, and availability depends on the source. Embercut does not download the full model archive.
