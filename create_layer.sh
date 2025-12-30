#!/bin/bash

# Create layer zip file
rm -f personal-finance-utils-layer.zip
(cd ./lambda/utils_layer && zip -r ../../personal-finance-utils-layer.zip .)

echo "Layer package created: personal-finance-utils-layer.zip"