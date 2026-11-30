# Pronósticos Fútbol

App Android que muestra probabilidades de los próximos partidos de LaLiga, Serie A, Ligue 1 y la Liga BetPlay.

## Cómo funciona

1. **Pronósticos (`backend/`)**: GitHub Actions corre `actualizar.py` dos veces al día. Baja la temporada en curso de ESPN, la junta con el historial (`data/historial.sqlite`, 36.740 partidos desde 2000), entrena un modelo Dixon-Coles y publica `pronosticos.json` en la rama `datos`.
2. **App (`android/`)**: Kotlin + Jetpack Compose. Descarga ese JSON y muestra los partidos por liga, con probabilidad de local, empate y visita, goles esperados, más de 2.5, ambos marcan y marcador más probable.
3. **Investigación (`investigacion/`)**: scripts que armaron el historial y la prueba del modelo (walk-forward desde 2019).

## Resultado de la prueba del modelo

El modelo acierta el 51-54 % en las ligas europeas, un poco menos que Bet365 (52-54 %), y apostar donde "ve valor" perdió dinero en la prueba. Es una referencia, no una garantía. Detalle en `investigacion/evaluacion.json`.

## Instalar la app

En la pestaña **Releases** del repositorio, abre "App Pronósticos Fútbol (última versión)" desde el celular, descarga `pronosticos-futbol.apk` e instálalo (Android pedirá permitir instalar apps de esta fuente).

## Correr a mano

```
pip install -r backend/requirements.txt
python backend/actualizar.py --historial data/historial.sqlite --salida public/pronosticos.json
```
