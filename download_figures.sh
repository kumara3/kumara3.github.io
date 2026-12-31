#!/usr/bin/env bash
# Downloads the paper figures used by the project pages into each projects/<name>/images/ folder.
# Run from the website root folder:  bash download_figures.sh
set -euo pipefail
UA="Mozilla/5.0 (personal research website figure fetch)"
get() { mkdir -p "$(dirname "$2")"; curl -fsSL -A "$UA" -o "$2" "$1" && echo "ok  $2" || echo "FAILED $2  <- $1"; }

# 1) Retina / Muller glia (IOVS 2023, CC BY-NC-ND 4.0) - PMC10399600
B=https://cdn.ncbi.nlm.nih.gov/pmc/blobs/6b8b/10399600
get $B/d09da771b485/iovs-64-11-2-f003.jpg projects/retina-muller-glia-fcd-lird/images/fig3.jpg
get $B/7c62bb85d54b/iovs-64-11-2-f004.jpg projects/retina-muller-glia-fcd-lird/images/fig4.jpg
get $B/a558444b5a09/iovs-64-11-2-f005.jpg projects/retina-muller-glia-fcd-lird/images/fig5.jpg
get $B/c829c6e003b0/iovs-64-11-2-f006.jpg projects/retina-muller-glia-fcd-lird/images/fig6.jpg
get $B/34c08410e1a2/iovs-64-11-2-f007.jpg projects/retina-muller-glia-fcd-lird/images/fig7.jpg

# 2) Thymus / 22q11.2 (J Hum Immun 2025, CC BY 4.0)
#    Rockefeller serves TIFFs; convert to PNG if ImageMagick is installed.
get https://cdn.rupress.org/view-large/figure/9582873/JHI_20250143_GA.tif   projects/thymus-22q11-minoxidil/images/graphical-abstract.tif
get https://cdn.rupress.org/view-large/figure/9582885/JHI_20250143_Fig1.tif projects/thymus-22q11-minoxidil/images/fig1.tif
get https://cdn.rupress.org/view-large/figure/9582899/JHI_20250143_Fig3.tif projects/thymus-22q11-minoxidil/images/fig3.tif
if command -v magick >/dev/null; then
  for f in projects/thymus-22q11-minoxidil/images/*.tif; do magick "$f" "${f%.tif}.png" && rm "$f"; done
else
  echo "NOTE: install ImageMagick or save the thymus figures as PNG by hand"
  echo "      (if the .tif links open a web page, use 'Download slide' on the article's figure)."
fi

# 3) FECD meta-analysis (PLOS ONE 2023, CC BY 4.0)
P="https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0295542.g00"
for i in 1 2 3 4 5 6; do get "${P}${i}" projects/fecd-transcriptomic-meta-analysis/images/fig${i}.png; done

# 6) ZMYND8 (JCI 2018) - PMC5919820
Z=https://cdn.ncbi.nlm.nih.gov/pmc/blobs/10d3/5919820
get $Z/e87d33740991/jci-128-95089-g006.jpg projects/zmynd8-hif-breast-cancer/images/fig2.jpg
get $Z/7cf8f01dfb02/jci-128-95089-g011.jpg projects/zmynd8-hif-breast-cancer/images/fig7.jpg
get $Z/44122446bfb5/jci-128-95089-g012.jpg projects/zmynd8-hif-breast-cancer/images/fig8.jpg

# 4) Mettl3 / PKD (Cell Metabolism 2021) and 5) IFI6 (Nature Microbiology 2018):
#    direct image links were not available. Save these by hand (right-click > Save image):
#    https://pmc.ncbi.nlm.nih.gov/articles/PMC8172529/figure/F4/  -> projects/pkd-mettl3-m6a/images/fig4.jpg
#    https://pmc.ncbi.nlm.nih.gov/articles/PMC8172529/figure/F6/  -> projects/pkd-mettl3-m6a/images/fig6.jpg
#    https://pmc.ncbi.nlm.nih.gov/articles/PMC6202210/figure/F1/  -> projects/ifi6-crispr-screen/images/fig1.jpg
mkdir -p projects/pkd-mettl3-m6a/images projects/ifi6-crispr-screen/images
echo "Done. Save the 3 manual figures listed at the bottom of this script."
