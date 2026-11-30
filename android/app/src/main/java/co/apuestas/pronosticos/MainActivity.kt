package co.apuestas.pronosticos

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.ScrollableTabRow
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToInt

sealed interface Estado {
    data object Cargando : Estado
    data class Listo(val datos: Pronosticos) : Estado
    data class Error(val mensaje: String) : Estado
}

class PronosticosViewModel : ViewModel() {
    private val _estado = MutableStateFlow<Estado>(Estado.Cargando)
    val estado: StateFlow<Estado> = _estado

    init { recargar() }

    fun recargar() {
        _estado.value = Estado.Cargando
        viewModelScope.launch {
            _estado.value = try {
                Estado.Listo(Repositorio.cargar())
            } catch (e: Exception) {
                Estado.Error(e.message ?: "No se pudieron cargar los pronósticos")
            }
        }
    }
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            MaterialTheme(colorScheme = if (isSystemInDarkTheme()) darkColorScheme() else lightColorScheme()) {
                Pantalla()
            }
        }
    }
}

private val COLOR_LOCAL = Color(0xFF2E7D32)
private val COLOR_EMPATE = Color(0xFF9E9E9E)
private val COLOR_VISITA = Color(0xFF1565C0)

private val formatoFecha = DateTimeFormatter.ofPattern("EEE d MMM · h:mm a", Locale.forLanguageTag("es-CO"))

private fun fechaLocal(utc: String): String = try {
    formatoFecha.format(Instant.parse(utc.replace("Z", ":00Z")).atZone(ZoneId.systemDefault()))
} catch (e: Exception) {
    utc
}

private fun pct(p: Double) = "${(p * 100).roundToInt()} %"

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Pantalla(vm: PronosticosViewModel = viewModel()) {
    val estado by vm.estado.collectAsStateWithLifecycle()
    var detalle by remember { mutableStateOf<Partido?>(null) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Pronósticos Fútbol") },
                actions = { TextButton(onClick = { vm.recargar() }) { Text("Actualizar") } },
            )
        },
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            when (val e = estado) {
                is Estado.Cargando -> CircularProgressIndicator(Modifier.align(Alignment.Center))
                is Estado.Error -> Column(
                    Modifier.align(Alignment.Center).padding(24.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text("No se pudieron cargar los pronósticos.", fontWeight = FontWeight.SemiBold)
                    Text(e.mensaje, style = MaterialTheme.typography.bodySmall)
                    Spacer(Modifier.height(12.dp))
                    Button(onClick = { vm.recargar() }) { Text("Reintentar") }
                }
                is Estado.Listo -> Contenido(e.datos) { detalle = it }
            }
        }
    }
    detalle?.let { DetallePartido(it) { detalle = null } }
}

@Composable
fun Contenido(datos: Pronosticos, alTocar: (Partido) -> Unit) {
    var pestana by remember { mutableIntStateOf(0) }
    val ligas = datos.ligas
    if (ligas.isEmpty()) {
        Text("No hay ligas en los datos.", Modifier.padding(16.dp)); return
    }
    Column {
        ScrollableTabRow(selectedTabIndex = pestana, edgePadding = 8.dp) {
            ligas.forEachIndexed { i, l ->
                Tab(selected = pestana == i, onClick = { pestana = i }, text = { Text(l.nombre) })
            }
        }
        val liga = ligas[pestana.coerceAtMost(ligas.size - 1)]
        LazyColumn(contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (liga.partidos.isEmpty()) {
                item { Text("No hay partidos en los próximos días.", Modifier.padding(8.dp)) }
            }
            items(liga.partidos, key = { it.id }) { p -> TarjetaPartido(p) { alTocar(p) } }
            item {
                Text(
                    "Actualizado: ${fechaLocal(datos.generadoUtc)}\n${datos.nota}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 8.dp),
                )
            }
        }
    }
}

@Composable
fun TarjetaPartido(p: Partido, alTocar: () -> Unit) {
    Card(Modifier.fillMaxWidth().clickable(onClick = alTocar)) {
        Column(Modifier.padding(14.dp)) {
            Text(fechaLocal(p.fechaUtc), style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(p.local, Modifier.weight(1f), fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(p.marcadorProbable, Modifier.padding(horizontal = 8.dp), style = MaterialTheme.typography.titleMedium)
                Text(p.visitante, Modifier.weight(1f), fontWeight = FontWeight.SemiBold, maxLines = 1,
                    overflow = TextOverflow.Ellipsis, textAlign = androidx.compose.ui.text.style.TextAlign.End)
            }
            Spacer(Modifier.height(10.dp))
            BarraProbabilidad(p.prob)
            Spacer(Modifier.height(4.dp))
            Row {
                Text("Local ${pct(p.prob.local)}", Modifier.weight(1f), color = COLOR_LOCAL, style = MaterialTheme.typography.bodySmall)
                Text("Empate ${pct(p.prob.empate)}", Modifier.weight(1f), style = MaterialTheme.typography.bodySmall,
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center)
                Text("Visita ${pct(p.prob.visitante)}", Modifier.weight(1f), color = COLOR_VISITA, style = MaterialTheme.typography.bodySmall,
                    textAlign = androidx.compose.ui.text.style.TextAlign.End)
            }
            p.aviso?.let {
                Spacer(Modifier.height(6.dp))
                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
            }
        }
    }
}

@Composable
fun BarraProbabilidad(t: Tripleta) {
    Row(Modifier.fillMaxWidth().height(10.dp).clip(RoundedCornerShape(5.dp))) {
        if (t.local > 0) Box(Modifier.weight(t.local.toFloat()).fillMaxSize().background(COLOR_LOCAL))
        if (t.empate > 0) Box(Modifier.weight(t.empate.toFloat()).fillMaxSize().background(COLOR_EMPATE))
        if (t.visitante > 0) Box(Modifier.weight(t.visitante.toFloat()).fillMaxSize().background(COLOR_VISITA))
    }
}

@Composable
fun DetallePartido(p: Partido, cerrar: () -> Unit) {
    AlertDialog(
        onDismissRequest = cerrar,
        confirmButton = { TextButton(onClick = cerrar) { Text("Cerrar") } },
        title = { Text("${p.local} vs ${p.visitante}") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(fechaLocal(p.fechaUtc) + (p.estadio?.let { " · $it" } ?: ""), style = MaterialTheme.typography.bodySmall)
                Fila("Gana ${p.local}", pct(p.prob.local), "cuota justa ${p.cuotaJusta.local}")
                Fila("Empate", pct(p.prob.empate), "cuota justa ${p.cuotaJusta.empate}")
                Fila("Gana ${p.visitante}", pct(p.prob.visitante), "cuota justa ${p.cuotaJusta.visitante}")
                Fila("Más de 2.5 goles", pct(p.masDe25), null)
                Fila("Ambos marcan", pct(p.ambosMarcan), null)
                Fila("Goles esperados", "${p.golesEsperados.local} - ${p.golesEsperados.visitante}", null)
                Fila("Marcador más probable", p.marcadorProbable, null)
                Text(
                    "Cuota justa = la cuota que pagaría si la probabilidad del modelo fuera exacta. " +
                        "Solo hay valor si la casa paga más que eso, y el modelo aún no le gana al mercado.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        },
    )
}

@Composable
private fun Fila(nombre: String, valor: String, extra: String?) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(nombre, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(valor, fontWeight = FontWeight.SemiBold)
        if (extra != null) {
            Spacer(Modifier.width(8.dp))
            Text(extra, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}
