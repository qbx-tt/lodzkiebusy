Jak to uruchomić

Ułóż w jednym folderze: generuj_dane.py, generuj_strone.py, faq.md, folder zasoby (z style.css i app.js) oraz Twoje pliki ZIP i XLSX. Potem:

python generuj_dane.py gtfs-lodz-suburban.zip GTFS_Builder_Template.xlsx docs --rejestr slugi.json
python generuj_strone.py docs --url https://TWOJA-NAZWA.github.io/NAZWA-REPO
Podgląd: cd docs, potem python -m http.server 8000, a w przeglądarce http://localhost:8000.

Raport kontrolny (raport.xlsx) trafia do osobnego folderu raporty, poza publikowaną stroną, żeby nie wylądował w internecie. Plik slugi.json trzymasz poza docs, ale w repozytorium, bo pilnuje stałych adresów stron.



py generuj_dane.py gtfs.zip gtfs.xlsx docs --rejestr slugi.json
py generuj_strone.py docs


py -m http.server 8000
py -m http.server 8000 --bind 0.0.0.0

