package co.apuestas.pronosticos

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.net.HttpURLConnection
import java.net.URL

// Estructura de pronosticos.json (lo genera backend/actualizar.py)

@Serializable
data class Pronosticos(
    @SerialName("generado_utc") val generadoUtc: String,
    val nota: String = "",
    val ligas: List<Liga> = emptyList(),
)

@Serializable
data class Liga(
    val id: String,
    val nombre: String,
    val temporada: String = "",
    val partidos: List<Partido> = emptyList(),
)

@Serializable
data class Partido(
    val id: String,
    @SerialName("fecha_utc") val fechaUtc: String,
    val fase: String? = null,
    val estadio: String? = null,
    val local: String,
    val visitante: String,
    val prob: Tripleta,
    @SerialName("cuota_justa") val cuotaJusta: Tripleta,
    @SerialName("goles_esperados") val golesEsperados: Goles,
    @SerialName("mas_de_2_5") val masDe25: Double,
    @SerialName("ambos_marcan") val ambosMarcan: Double,
    @SerialName("marcador_probable") val marcadorProbable: String,
    val aviso: String? = null,
)

@Serializable
data class Tripleta(val local: Double, val empate: Double, val visitante: Double)

@Serializable
data class Goles(val local: Double, val visitante: Double)

object Repositorio {
    private val json = Json { ignoreUnknownKeys = true }

    suspend fun cargar(url: String = BuildConfig.PRONOSTICOS_URL): Pronosticos = withContext(Dispatchers.IO) {
        // el parámetro evita que una caché intermedia devuelva un archivo viejo
        val con = URL("$url?t=${System.currentTimeMillis() / 60000}").openConnection() as HttpURLConnection
        con.connectTimeout = 15000
        con.readTimeout = 20000
        try {
            if (con.responseCode != 200) error("El servidor respondió ${con.responseCode}")
            json.decodeFromString(Pronosticos.serializer(), con.inputStream.bufferedReader().readText())
        } finally {
            con.disconnect()
        }
    }
}
