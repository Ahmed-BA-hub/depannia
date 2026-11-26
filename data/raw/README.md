# Données brutes

Les 13 notices d'utilisation officielles (PDF texte, en anglais) indexées par `scripts/ingest.py`. Marque, modèle et type viennent du catalogue `APPLIANCES` de `app/services/rag_engine.py` (le même sert au filtre lu dans les questions : le modèle nommé désigne sa notice ; sans modèle, DépannIA liste les notices de la marque ou du type nommés). Les notices se téléchargent à la main : liens en bas de page.

| Fichier | Marque | Modèle | Type | Pages | Source |
| :--- | :--- | :--- | :--- | :-: | :--- |
| `beko_bdin38540.pdf` | Beko | BDIN38540 | lave-vaisselle | 48 | beko.com |
| `beko_bdis35030.pdf` | Beko | BDIS35030 | lave-vaisselle | 48 | beko.com |
| `beko_dfn28r22b.pdf` | Beko | DFN28R22B | lave-vaisselle | 49 | beko.com |
| `beko_bflb1010w.pdf` | Beko | BFLB1010W | lave-linge | 40 | beko.com |
| `beko_b5wfst6914111w.pdf` | Beko | B5WFST6914111W | lave-linge | 48 | beko.com |
| `beko_cng4601dvps.pdf` | Beko | CNG4601DVPS | réfrigérateur-congélateur | 28 | beko.com |
| `bosch_wau28460my.pdf` | Bosch | WAU28460MY | lave-linge | 48 | bosch-home.com |
| `bosch_wgg25402gb.pdf` | Bosch | WGG25402GB | lave-linge | 56 | bosch-home.com |
| `bosch_wgj25400gb.pdf` | Bosch | WGJ25400GB | lave-linge | 52 | bsh-group.com |
| `lg_f4v309wnw.pdf` | LG | F4V309WNW | lave-linge | 52 | notice LG, copie d'un revendeur (appliancesdirect.co.uk) |
| `samsung_rb36t620esa.pdf` | Samsung | RB36T620ESA | réfrigérateur-congélateur | 68 | notice Samsung, copie d'un revendeur (appliancesdirect.co.uk) |
| `electrolux_kod3h50bk.pdf` | Electrolux | KOD3H50BK | four | 24 | electrolux.in |
| `electrolux_eob2100cox.pdf` | Electrolux | EOB2100COX | four | 24 | electrolux.co.id |
| **Total** | **5 marques** | **13 modèles** | **4 types** | **585** | |

LG et Samsung ne donnent pas de lien direct vers leurs PDF : leurs notices officielles viennent de la copie publiée par un revendeur. Ce sont les notices des fabricants : elles restent leur propriété et servent uniquement à ce projet pédagogique.

## Liens de téléchargement

Ouvrir le lien dans un navigateur, puis enregistrer le PDF dans `data/raw/` sous le nom indiqué.

- `beko_bdin38540.pdf` : https://www.beko.com/content/dam/czechia-cz-aem/czechia-cz-aemProductCatalog/product-documents/7652893977-BDIN38540/en-GB-7652893977-MDM2-USER-MANUAL-FILE-en-GB.pdf
- `beko_bdis35030.pdf` : https://www.beko.com/content/dam/czechia-cz-aem/czechia-cz-aemProductCatalog/product-documents/7627892635-BDIS35030/en-GB-7627892635-MDM2-USER-MANUAL-FILE-en-GB.pdf
- `beko_dfn28r22b.pdf` : https://www.beko.com/content/dam/malta-mt-aem/malta-mt-aemProductCatalog/product-documents/7647753877-DFN28R22B/en-US-7647753877-202005041134367-User-Manual---File-Longen-US.pdf
- `beko_bflb1010w.pdf` : https://www.beko.com/content/dam/australia-au-aem/australia-au-aemProductCatalog/product-documents/457100052700-BFLB1010W/en-GB-457100052700-MDM2-USER-MANUAL-FILE-en-GB.pdf
- `beko_b5wfst6914111w.pdf` : https://www.beko.com/content/dam/greece-gr-aem/greece-gr-aemProductCatalog/product-documents/7178557000-B5WFST6914111W/en-US-7178557000-MDM2-USER-MANUAL-FILE-en-US.pdf
- `beko_cng4601dvps.pdf` : https://www.beko.com/content/dam/malta-mt-aem/malta-mt-aemProductCatalog/product-documents/7524320003-CNG4601DVPS/en-US-7524320003-202108191043331-User-Manual---File-Longen-US.pdf
- `bosch_wau28460my.pdf` : https://media3.bosch-home.com/Documents/9001365599_F.pdf
- `bosch_wgg25402gb.pdf` : https://media3.bosch-home.com/Documents/9001786892_C.pdf
- `bosch_wgj25400gb.pdf` : https://media3.bsh-group.com/Documents/9002102873_A.pdf
- `lg_f4v309wnw.pdf` : https://www.appliancesdirect.co.uk/PDFs/F4V309WNW_UserManual1.PDF
- `samsung_rb36t620esa.pdf` : https://www.appliancesdirect.co.uk/PDFs/RB36T620ESA/EU_UserManual1.PDF
- `electrolux_kod3h50bk.pdf` : https://www.electrolux.in/globalassets/appliances/ovens/kod3h50bk/2c6a9af4-d89c-4c2e-986a-035d3c62ae11.pdf
- `electrolux_eob2100cox.pdf` : https://www.electrolux.co.id/globalassets/5-support/manuals/en-sg/eob2100cox-user-manunal-en-sg.pdf
