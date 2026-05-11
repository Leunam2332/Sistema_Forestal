# =============================================================================
# analisis_especies.R
# Sistema Forestal ETFNM — Análisis estadístico de diversidad de especies
#
# Argumentos (vía línea de comandos):
#   args[1] = ruta al CSV de entrada (generado por Python desde SQLite)
#   args[2] = ruta de salida del PNG de frecuencia de aparición
#   args[3] = ruta de salida del PNG de curva de acumulación
#   args[4] = nivel de análisis: "sitio" o "predio"
#   args[5] = nombre del estudio (para títulos)
#
# Paquetes requeridos: vegan, ggplot2, dplyr, tidyr
# Instalar con: install.packages(c("vegan","ggplot2","dplyr","tidyr"))
# =============================================================================

suppressPackageStartupMessages({
  library(vegan)
  library(ggplot2)
  library(dplyr)
  library(tidyr)
})

# ── 0. Argumentos ─────────────────────────────────────────────────────────────
args        <- commandArgs(trailingOnly = TRUE)
ruta_csv    <- args[1]
ruta_freq   <- args[2]
ruta_curva  <- args[3]
nivel       <- ifelse(length(args) >= 4, args[4], "sitio")
nom_estudio <- ifelse(length(args) >= 5, args[5], "Estudio")

# ── 1. Lectura y limpieza de datos ────────────────────────────────────────────
df <- read.csv(ruta_csv, fileEncoding = "UTF-8", stringsAsFactors = FALSE)

# Columnas esperadas: sitio, rodal, nombre_comun, nombre_cientifico
# Eliminar registros sin nombre de especie o con valor centinela
df <- df %>%
  filter(
    !is.na(nombre_cientifico),
    nombre_cientifico != "",
    nombre_cientifico != "-",
    nombre_cientifico != "No Especies de Interes",
    !is.na(nombre_comun),
    nombre_comun != "No Especies de Interes"
  ) %>%
  mutate(
    # Normalizar nombre para evitar duplicados por mayúsculas/espacios
    especie_key = trimws(tolower(nombre_cientifico)),
    etiqueta    = paste0(nombre_comun, "\n(", nombre_cientifico, ")")
  )

if (nrow(df) == 0) {
  message("ERROR: No hay registros de especies validos en el CSV.")
  quit(status = 1)
}

# ── 2. Definir unidad de agrupación según nivel ───────────────────────────────
# "sitio"  → cada combinación sitio_plano + rodal es una unidad de muestreo
# "predio" → todo el estudio es una unidad, se agrupa por rodal
df <- df %>%
  mutate(
    unidad = if (nivel == "predio") {
      rodal
    } else {
      paste0(rodal, "-S", sitio)
    }
  )

# ── 3. Tabla de presencia/ausencia por unidad ─────────────────────────────────
# Para frecuencia de aparición: nº de unidades en que aparece cada especie
presencia <- df %>%
  distinct(unidad, especie_key, etiqueta) %>%
  group_by(especie_key, etiqueta) %>%
  summarise(
    frecuencia_abs  = n_distinct(unidad),
    .groups = "drop"
  ) %>%
  mutate(
    total_unidades  = n_distinct(df$unidad),
    frecuencia_rel  = round(frecuencia_abs / total_unidades * 100, 1)
  ) %>%
  arrange(desc(frecuencia_abs))

# ── 4. Gráfico 1: Tabla de frecuencia de aparición ───────────────────────────
titulo_freq <- paste0(
  "Frecuencia de Aparición de Especies\n",
  nom_estudio,
  " — Nivel: ", ifelse(nivel == "predio", "Predio (por rodal)", "Sitio")
)

p_freq <- ggplot(
    presencia,
    aes(
      x    = reorder(etiqueta, frecuencia_abs),
      y    = frecuencia_abs,
      fill = frecuencia_rel
    )
  ) +
  geom_col(width = 0.7, show.legend = TRUE) +
  geom_text(
    aes(label = paste0(frecuencia_abs, " (", frecuencia_rel, "%)")),
    hjust = -0.1,
    size  = 3.2,
    color = "#2c3e50"
  ) +
  coord_flip() +
  scale_fill_gradient(
    low    = "#aed6f1",
    high   = "#1a5276",
    name   = "Frecuencia\nrelativa (%)"
  ) +
  scale_y_continuous(
    expand = expansion(mult = c(0, 0.18))
  ) +
  labs(
    title   = titulo_freq,
    x       = NULL,
    y       = paste0("Número de ", ifelse(nivel == "predio", "rodales", "sitios"),
                     " en que aparece"),
    caption = paste0(
      "Total de unidades de muestreo: ", unique(presencia$total_unidades),
      "  |  Total de especies registradas: ", nrow(presencia)
    )
  ) +
  theme_minimal(base_size = 11) +
  theme(
    plot.title       = element_text(face = "bold", size = 12, hjust = 0.5),
    axis.text.y      = element_text(size = 9),
    panel.grid.major.y = element_blank(),
    legend.position  = "right",
    plot.caption     = element_text(size = 8, color = "gray50")
  )

# Altura dinámica: mínimo 5 pulgadas, más 0.35 por especie adicional
altura_freq <- max(5, nrow(presencia) * 0.42 + 2)
ggsave(ruta_freq, plot = p_freq, width = 11, height = altura_freq,
       dpi = 150, bg = "white")
message("OK: Grafico de frecuencia guardado en ", ruta_freq)


# ── 5. Curva de acumulación de especies ───────────────────────────────────────
# Construir matriz de comunidad: filas = unidades, columnas = especies
unidades  <- sort(unique(df$unidad))
especies  <- sort(unique(df$especie_key))
n_unid    <- length(unidades)
n_esp     <- length(especies)

# Matriz binaria presencia/ausencia
mat <- matrix(0, nrow = n_unid, ncol = n_esp,
              dimnames = list(unidades, especies))
for (i in seq_len(nrow(df))) {
  u <- df$unidad[i]
  e <- df$especie_key[i]
  mat[u, e] <- 1
}

# Calcular curva con vegan::specaccum
# method = "random" con 999 permutaciones para IC al 95%
set.seed(2024)   # reproducibilidad
acc <- specaccum(mat, method = "random", permutations = 999)

# Extraer datos para ggplot
df_curva <- data.frame(
  sitios   = acc$sites,
  especies = acc$richness,
  sd       = acc$sd
) %>%
  mutate(
    ic_inf = especies - 1.96 * sd,
    ic_sup = especies + 1.96 * sd,
    ic_inf = pmax(ic_inf, 0)
  )

# Calcular el número de especies al añadir la última unidad
# para anotar en la curva
punto_final <- tail(df_curva, 1)

titulo_curva <- paste0(
  "Curva de Acumulación de Especies\n",
  nom_estudio,
  " — Nivel: ", ifelse(nivel == "predio", "Predio (por rodal)", "Sitio")
)

p_curva <- ggplot(df_curva, aes(x = sitios, y = especies)) +
  # Banda de intervalo de confianza al 95%
  geom_ribbon(
    aes(ymin = ic_inf, ymax = ic_sup),
    fill  = "#aed6f1",
    alpha = 0.45
  ) +
  # Línea principal
  geom_line(color = "#1a5276", linewidth = 1.2) +
  geom_point(color = "#1a5276", size = 2.2) +
  # Punto y anotación final
  geom_point(
    data  = punto_final,
    color = "#e74c3c",
    size  = 4
  ) +
  annotate(
    "text",
    x     = punto_final$sitios,
    y     = punto_final$especies + max(df_curva$especies) * 0.06,
    label = paste0("S = ", round(punto_final$especies, 0), " spp."),
    color = "#c0392b",
    fontface = "bold",
    size  = 3.8
  ) +
  scale_x_continuous(
    breaks = scales::pretty_breaks(n = min(n_unid, 10))
  ) +
  labs(
    title    = titulo_curva,
    x        = paste0("Número de ", ifelse(nivel == "predio", "rodales", "sitios"),
                      " acumulados"),
    y        = "Riqueza acumulada de especies",
    subtitle = paste0(
      "Banda sombreada: IC 95% (999 permutaciones aleatorias)"
    ),
    caption  = paste0(
      "Método: specaccum (vegan) — Unidades: ", n_unid,
      " — Especies registradas: ", n_esp
    )
  ) +
  theme_minimal(base_size = 11) +
  theme(
    plot.title    = element_text(face = "bold", size = 12, hjust = 0.5),
    plot.subtitle = element_text(size = 9, color = "gray40", hjust = 0.5),
    plot.caption  = element_text(size = 8, color = "gray50"),
    panel.grid.minor = element_blank()
  )

ggsave(ruta_curva, plot = p_curva, width = 9, height = 6,
       dpi = 150, bg = "white")
message("OK: Curva de acumulacion guardada en ", ruta_curva)
