# MyAI — prywatny asystent z pamięcią

Minimalny interfejs czatu, trwała historia SQLite i pamięć długoterminowa oparta na historii SQLite, indeksie FTS5 do wyszukiwania dawnych wiadomości oraz ręcznie dodawanych wspomnieniach. Backend działa w Google Colab, a Colab udostępnia stronę przez tymczasowy Cloudflare Tunnel.

## Ważne ograniczenia
- Darmowy Colab nie gwarantuje GPU ani stałej dostępności. Sesja może zostać rozłączona.
- Publiczny adres tunelu jest tymczasowy i zmienia się po ponownym uruchomieniu. Dostęp chroni logowanie HTTP Basic.
- Dane na zamontowanym Google Drive przetrwają restart runtime; pliki tymczasowe Colaba nie.
- „Nielimitowana rozmowa” oznacza trwałe zapisywanie dowolnie długiej historii. Model nie widzi całej historii naraz: aplikacja przekazuje ostatnie wiadomości, streszczenie i trafne wspomnienia. Jakość pamięci zależy od modelu.
- AirLLM może działać wolno i nie każdy model/wersja biblioteki będzie kompatybilna. Notebook zawiera konfigurowalny model oraz tryb testowy. Najpierw przetestuj mały model.

## Zawartość
- `app/main.py` — FastAPI, logowanie, SQLite, API czatu i pamięci.
- `app/model_backend.py` — adapter AirLLM.
- `app/static/index.html` — minimalistyczny interfejs.
- `colab/MyAI_Colab.ipynb` — notebook uruchomieniowy.

## Uruchomienie
1. Wgraj całe repozytorium na GitHub (repozytorium prywatne).
2. Otwórz `colab/MyAI_Colab.ipynb` w Google Colab.
3. Wybierz **Runtime → Change runtime type → T4 GPU** (jeśli dostępny).
4. Uruchom komórki po kolei, ustaw hasło, model i potwierdź montowanie Google Drive.
5. Otwórz wygenerowany adres `https://....trycloudflare.com` i zaloguj się:
   - użytkownik: `myai`
   - hasło: to, które ustawiłeś w notebooku.

## Prywatność
- Ustaw mocne, unikalne hasło. Nie publikuj adresu tunelu.
- Nie umieszczaj haseł ani tokenów w repozytorium.
- To projekt osobisty/prototypowy, nie audytowany system bezpieczeństwa. Do stałej usługi użyj serwera z trwałym dyskiem, HTTPS, aktualizacjami i dodatkowymi zabezpieczeniami.
