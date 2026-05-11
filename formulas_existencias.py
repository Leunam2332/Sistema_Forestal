# formulas_existencias.py
# Módulo de cálculo de existencias forestales por especie.
# Proyecto: Sistema Forestal - Estimación de Existencias
# Cada función recibe los mismos parámetros y retorna un 
# diccionario vacío que se llenará en pasos posteriores.

import math
from collections import defaultdict


def calcular_candelilla(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Candelilla (Euphorbia antisyphilitica).
	Con estadios. Biomasa calculada con fórmula de volumen elipsoide.
	Posibilidad 80%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 80) or 80)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	acumulado = {
		"adulto": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"juvenil": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"renuevo": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
	}
	biomasa_registros_adulto = defaultdict(list)

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue

		estadio_raw = str(reg.get("estadio", "")).strip().lower()
		if estadio_raw in ("adulto", "aprovechable"):
			estadio = "adulto"
		elif estadio_raw == "juvenil":
			estadio = "juvenil"
		elif estadio_raw == "renuevo":
			estadio = "renuevo"
		else:
			continue

		num_indv = _to_int(reg.get("num_indv", 0), 0)
		acumulado[estadio][nombre_rodal]["ind_totales"] += num_indv

		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[estadio][nombre_rodal]["sitios"].add(str(sitio).strip())

		cob_ns = _to_float(reg.get("cob_ns", 0.0), 0.0)
		cob_eo = _to_float(reg.get("cob_eo", 0.0), 0.0)
		alt_prom = _to_float(reg.get("alt_prom", 0.0), 0.0)
		cob_prom_directo = _to_float(reg.get("cob_prom", 0.0), 0.0)
		if cob_prom_directo > 0:
			cob_prom = cob_prom_directo
		elif cob_ns > 0 and cob_eo > 0:
			cob_prom = (cob_ns + cob_eo) / 2.0
		else:
			cob_prom = 0.0

		biomasa_kg = 0.0
		if cob_prom > 0 and alt_prom > 0:
			try:
				vol_biomasa_cm3 = (math.pi * cob_ns * cob_eo * alt_prom) / 4.0
				biomasa_kg = 0.0002620 * (vol_biomasa_cm3 ** 0.7736)
				_ = num_indv * biomasa_kg
				_ = 0.00024 + (cob_prom ** 2 * 1.405601) + (0.798109 * alt_prom ** 2)
			except Exception:
				biomasa_kg = 0.0

		if estadio == "adulto":
			biomasa_registros_adulto[nombre_rodal].append(float(biomasa_kg))

	rodales_nombres = set(rodal_superficie.keys())
	for est in ("adulto", "juvenil", "renuevo"):
		rodales_nombres.update(acumulado[est].keys())
	rodales_nombres = sorted(rodales_nombres)

	datos_rodal = {"adulto": {}, "juvenil": {}, "renuevo": {}}
	analisis = {}
	planta_aprovechable = {}
	biomasa = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_biomasa_aprov_kg = 0.0

	for nombre_rodal in rodales_nombres:
		prom_ha_por_estadio = {}
		prom_sitio_por_estadio = {}

		for est in ("adulto", "juvenil", "renuevo"):
			ind_totales = acumulado[est][nombre_rodal]["ind_totales"]
			n_sitios = len(acumulado[est][nombre_rodal]["sitios"])
			ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
			ind_prom_redondeado = math.floor(ind_prom_sitio)

			datos_rodal[est][nombre_rodal] = {
				"ind_totales": int(ind_totales),
				"ind_prom_sitio": float(ind_prom_sitio),
				"ind_prom_redondeado": int(ind_prom_redondeado),
			}

			prom_sitio_por_estadio[est] = int(ind_prom_redondeado)
			prom_ha_por_estadio[est] = int(ind_prom_redondeado * factor_ha)

		total_prom_sitio = (
			prom_sitio_por_estadio["adulto"]
			+ prom_sitio_por_estadio["juvenil"]
			+ prom_sitio_por_estadio["renuevo"]
		)
		total_prom_ha = (
			prom_ha_por_estadio["adulto"]
			+ prom_ha_por_estadio["juvenil"]
			+ prom_ha_por_estadio["renuevo"]
		)

		pct_adulto = (prom_ha_por_estadio["adulto"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_juvenil = (prom_ha_por_estadio["juvenil"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_renuevo = (prom_ha_por_estadio["renuevo"] / total_prom_ha * 100.0) if total_prom_ha else 0.0

		posibilidad_ha = math.floor(prom_ha_por_estadio["adulto"] * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"aprovechable": {
				"prom_sitio": int(prom_sitio_por_estadio["adulto"]),
				"prom_ha": int(prom_ha_por_estadio["adulto"]),
				"pct": float(round(pct_adulto, 2)),
				"posibilidad_ha": int(posibilidad_ha),
			},
			"juvenil": {
				"prom_sitio": int(prom_sitio_por_estadio["juvenil"]),
				"prom_ha": int(prom_ha_por_estadio["juvenil"]),
				"pct": float(round(pct_juvenil, 2)),
			},
			"renuevo": {
				"prom_sitio": int(prom_sitio_por_estadio["renuevo"]),
				"prom_ha": int(prom_ha_por_estadio["renuevo"]),
				"pct": float(round(pct_renuevo, 2)),
			},
			"total": {
				"prom_sitio": int(total_prom_sitio),
				"prom_ha": int(total_prom_ha),
			},
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_aprov_ha = int(prom_ha_por_estadio["adulto"])
		total_plantas = math.floor(plantas_aprov_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_aprov_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		adultos_biomasa = biomasa_registros_adulto.get(nombre_rodal, [])
		biomasa_prom_kg = (sum(adultos_biomasa) / len(adultos_biomasa)) if adultos_biomasa else 0.0
		biomasa_prom_redondeado = math.floor(biomasa_prom_kg)
		biomasa_total_aprov_kg = float(posibilidad_plantas * biomasa_prom_redondeado)
		biomasa_total_aprov_ton = float(round(biomasa_total_aprov_kg / 1000.0, 2))

		biomasa[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"biomasa_prom_kg": float(biomasa_prom_kg),
			"biomasa_prom_redondeado": int(biomasa_prom_redondeado),
			"superficie": float(superficie),
			"biomasa_total_aprov_kg": float(biomasa_total_aprov_kg),
			"biomasa_total_aprov_ton": float(biomasa_total_aprov_ton),
			"desglose_ton": float(biomasa_total_aprov_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_biomasa_aprov_kg += biomasa_total_aprov_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"biomasa": biomasa,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"biomasa_total_aprov_kg": float(tot_biomasa_aprov_kg),
			"biomasa_total_aprov_ton": float(round(tot_biomasa_aprov_kg / 1000.0, 2)),
		},
	}


def calcular_cortadillo(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Cortadillo (Nolina cespitifera).
	Sin estadios. Biomasa calculada con modelo lineal de cobertura.
	Posibilidad 80%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 80) or 80)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	acumulado = defaultdict(lambda: {"ind_totales": 0, "sitios": set(), "biomasa_hoja": []})

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue

		acumulado[nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)

		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[nombre_rodal]["sitios"].add(str(sitio).strip())

		cob_ns = _to_float(reg.get("cob_ns", 0.0), 0.0)
		cob_eo = _to_float(reg.get("cob_eo", 0.0), 0.0)
		cob_prom_directo = _to_float(reg.get("cob_prom", 0.0), 0.0)
		if cob_prom_directo > 0:
			cob_prom = cob_prom_directo
		elif cob_ns > 0 and cob_eo > 0:
			cob_prom = (cob_ns + cob_eo) / 2.0
		else:
			cob_prom = 0.0
		biomasa_hoja_verde_kg = 0.0
		if cob_prom > 0:
			biomasa_hoja_verde_kg = -0.4081 + (0.018497 * cob_prom)
		acumulado[nombre_rodal]["biomasa_hoja"].append(float(biomasa_hoja_verde_kg))

	rodales_nombres = sorted(set(rodal_superficie.keys()) | set(acumulado.keys()))

	datos_rodal = {"general": {}}
	analisis = {}
	planta_aprovechable = {}
	biomasa = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_biomasa_aprov_kg = 0.0

	for nombre_rodal in rodales_nombres:
		ind_totales = acumulado[nombre_rodal]["ind_totales"]
		n_sitios = len(acumulado[nombre_rodal]["sitios"])
		ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
		ind_prom_redondeado = math.floor(ind_prom_sitio)

		biomasa_hoja_vals = acumulado[nombre_rodal]["biomasa_hoja"]
		biomasa_hoja_prom = (sum(biomasa_hoja_vals) / len(biomasa_hoja_vals)) if biomasa_hoja_vals else 0.0
		biomasa_hoja_redondeado = math.floor(biomasa_hoja_prom)

		datos_rodal["general"][nombre_rodal] = {
			"ind_totales": int(ind_totales),
			"ind_prom_sitio": float(ind_prom_sitio),
			"ind_prom_redondeado": int(ind_prom_redondeado),
			"biomasa_hoja_prom": float(biomasa_hoja_prom),
			"biomasa_hoja_redondeado": int(biomasa_hoja_redondeado),
		}

		prom_sitio = int(ind_prom_redondeado)
		prom_ha = int(prom_sitio * factor_ha)
		posibilidad_ha = math.floor(prom_ha * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"general": {
				"prom_sitio": int(prom_sitio),
				"prom_ha": int(prom_ha),
				"posibilidad_ha": int(posibilidad_ha),
			}
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_ha = int(prom_ha)
		total_plantas = math.floor(plantas_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		biomasa_aprov_kg = float(posibilidad_plantas * biomasa_hoja_redondeado)
		biomasa_aprov_ton = float(round(biomasa_aprov_kg / 1000.0, 2))

		biomasa[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"biomasa_hoja_prom_kg": float(biomasa_hoja_prom),
			"biomasa_hoja_redondeado": int(biomasa_hoja_redondeado),
			"superficie": float(superficie),
			"biomasa_aprov_kg": float(biomasa_aprov_kg),
			"biomasa_aprov_ton": float(biomasa_aprov_ton),
			"desglose_ton": float(biomasa_aprov_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_biomasa_aprov_kg += biomasa_aprov_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"biomasa": biomasa,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"biomasa_aprov_kg": float(tot_biomasa_aprov_kg),
			"biomasa_aprov_ton": float(round(tot_biomasa_aprov_kg / 1000.0, 2)),
		},
	}


def calcular_gobernadora(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Gobernadora (Larrea tridentata).
	Con estadios. Biomasa con peso manual por planta.
	Posibilidad 10%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 10) or 10)
	peso_promedio_kg = float(params.get("peso_promedio_kg", 0.0) or 0.0)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	# Paso A: agregar por rodal y estadio
	acumulado = {
		"adulto": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"juvenil": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"renuevo": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
	}

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue
		estadio_raw = str(reg.get("estadio", "")).strip().lower()
		if estadio_raw in ("adulto", "aprovechable"):
			estadio = "adulto"
		elif estadio_raw == "juvenil":
			estadio = "juvenil"
		elif estadio_raw == "renuevo":
			estadio = "renuevo"
		else:
			continue

		acumulado[estadio][nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)
		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[estadio][nombre_rodal]["sitios"].add(str(sitio).strip())

	rodales_nombres = set(rodal_superficie.keys())
	for est in ("adulto", "juvenil", "renuevo"):
		rodales_nombres.update(acumulado[est].keys())
	rodales_nombres = sorted(rodales_nombres)

	datos_rodal = {"adulto": {}, "juvenil": {}, "renuevo": {}}
	analisis = {}
	planta_aprovechable = {}
	biomasa = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_biomasa_kg = 0.0

	for nombre_rodal in rodales_nombres:
		prom_ha_por_estadio = {}
		prom_sitio_por_estadio = {}

		for est in ("adulto", "juvenil", "renuevo"):
			ind_totales = acumulado[est][nombre_rodal]["ind_totales"]
			n_sitios = len(acumulado[est][nombre_rodal]["sitios"])
			ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
			ind_prom_redondeado = math.floor(ind_prom_sitio)

			datos_rodal[est][nombre_rodal] = {
				"ind_totales": int(ind_totales),
				"ind_prom_sitio": float(ind_prom_sitio),
				"ind_prom_redondeado": int(ind_prom_redondeado),
			}

			prom_sitio_por_estadio[est] = int(ind_prom_redondeado)
			prom_ha_por_estadio[est] = int(ind_prom_redondeado * factor_ha)

		total_prom_sitio = (
			prom_sitio_por_estadio["adulto"]
			+ prom_sitio_por_estadio["juvenil"]
			+ prom_sitio_por_estadio["renuevo"]
		)
		total_prom_ha = (
			prom_ha_por_estadio["adulto"]
			+ prom_ha_por_estadio["juvenil"]
			+ prom_ha_por_estadio["renuevo"]
		)

		pct_adulto = (prom_ha_por_estadio["adulto"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_juvenil = (prom_ha_por_estadio["juvenil"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_renuevo = (prom_ha_por_estadio["renuevo"] / total_prom_ha * 100.0) if total_prom_ha else 0.0

		posibilidad_ha = math.floor(prom_ha_por_estadio["adulto"] * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"aprovechable": {
				"prom_sitio": int(prom_sitio_por_estadio["adulto"]),
				"prom_ha": int(prom_ha_por_estadio["adulto"]),
				"pct": float(round(pct_adulto, 2)),
				"posibilidad_ha": int(posibilidad_ha),
			},
			"juvenil": {
				"prom_sitio": int(prom_sitio_por_estadio["juvenil"]),
				"prom_ha": int(prom_ha_por_estadio["juvenil"]),
				"pct": float(round(pct_juvenil, 2)),
			},
			"renuevo": {
				"prom_sitio": int(prom_sitio_por_estadio["renuevo"]),
				"prom_ha": int(prom_ha_por_estadio["renuevo"]),
				"pct": float(round(pct_renuevo, 2)),
			},
			"total": {
				"prom_sitio": int(total_prom_sitio),
				"prom_ha": int(total_prom_ha),
			},
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_aprov_ha = int(prom_ha_por_estadio["adulto"])
		total_plantas = math.floor(plantas_aprov_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_aprov_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		biomasa_kg = float(math.floor(posibilidad_plantas * peso_promedio_kg))
		biomasa_ton = float(round(biomasa_kg / 1000.0, 2))

		biomasa[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"peso_promedio_kg": float(peso_promedio_kg),
			"superficie": float(superficie),
			"biomasa_kg": float(biomasa_kg),
			"biomasa_ton": float(biomasa_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_biomasa_kg += biomasa_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"biomasa": biomasa,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"biomasa_kg": float(tot_biomasa_kg),
			"biomasa_ton": float(round(tot_biomasa_kg / 1000.0, 2)),
		},
	}


def calcular_hojasen(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Hojasen (Flourensia cernua).
	Con estadios. Biomasa con peso manual por planta.
	Posibilidad 1%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 1) or 1)
	peso_promedio_kg = float(params.get("peso_promedio_kg", 0.0) or 0.0)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	# Paso A: agregar por rodal y estadio
	acumulado = {
		"adulto": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"juvenil": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"renuevo": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
	}

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue
		estadio_raw = str(reg.get("estadio", "")).strip().lower()
		if estadio_raw in ("adulto", "aprovechable"):
			estadio = "adulto"
		elif estadio_raw == "juvenil":
			estadio = "juvenil"
		elif estadio_raw == "renuevo":
			estadio = "renuevo"
		else:
			continue

		acumulado[estadio][nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)
		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[estadio][nombre_rodal]["sitios"].add(str(sitio).strip())

	rodales_nombres = set(rodal_superficie.keys())
	for est in ("adulto", "juvenil", "renuevo"):
		rodales_nombres.update(acumulado[est].keys())
	rodales_nombres = sorted(rodales_nombres)

	datos_rodal = {"adulto": {}, "juvenil": {}, "renuevo": {}}
	analisis = {}
	planta_aprovechable = {}
	biomasa = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_biomasa_kg = 0.0

	for nombre_rodal in rodales_nombres:
		prom_ha_por_estadio = {}
		prom_sitio_por_estadio = {}

		for est in ("adulto", "juvenil", "renuevo"):
			ind_totales = acumulado[est][nombre_rodal]["ind_totales"]
			n_sitios = len(acumulado[est][nombre_rodal]["sitios"])
			ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
			ind_prom_redondeado = math.floor(ind_prom_sitio)

			datos_rodal[est][nombre_rodal] = {
				"ind_totales": int(ind_totales),
				"ind_prom_sitio": float(ind_prom_sitio),
				"ind_prom_redondeado": int(ind_prom_redondeado),
			}

			prom_sitio_por_estadio[est] = int(ind_prom_redondeado)
			prom_ha_por_estadio[est] = int(ind_prom_redondeado * factor_ha)

		total_prom_sitio = (
			prom_sitio_por_estadio["adulto"]
			+ prom_sitio_por_estadio["juvenil"]
			+ prom_sitio_por_estadio["renuevo"]
		)
		total_prom_ha = (
			prom_ha_por_estadio["adulto"]
			+ prom_ha_por_estadio["juvenil"]
			+ prom_ha_por_estadio["renuevo"]
		)

		pct_adulto = (prom_ha_por_estadio["adulto"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_juvenil = (prom_ha_por_estadio["juvenil"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_renuevo = (prom_ha_por_estadio["renuevo"] / total_prom_ha * 100.0) if total_prom_ha else 0.0

		posibilidad_ha = math.floor(prom_ha_por_estadio["adulto"] * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"aprovechable": {
				"prom_sitio": int(prom_sitio_por_estadio["adulto"]),
				"prom_ha": int(prom_ha_por_estadio["adulto"]),
				"pct": float(round(pct_adulto, 2)),
				"posibilidad_ha": int(posibilidad_ha),
			},
			"juvenil": {
				"prom_sitio": int(prom_sitio_por_estadio["juvenil"]),
				"prom_ha": int(prom_ha_por_estadio["juvenil"]),
				"pct": float(round(pct_juvenil, 2)),
			},
			"renuevo": {
				"prom_sitio": int(prom_sitio_por_estadio["renuevo"]),
				"prom_ha": int(prom_ha_por_estadio["renuevo"]),
				"pct": float(round(pct_renuevo, 2)),
			},
			"total": {
				"prom_sitio": int(total_prom_sitio),
				"prom_ha": int(total_prom_ha),
			},
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_aprov_ha = int(prom_ha_por_estadio["adulto"])
		total_plantas = math.floor(plantas_aprov_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_aprov_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		biomasa_kg = float(math.floor(posibilidad_plantas * peso_promedio_kg))
		biomasa_ton = float(round(biomasa_kg / 1000.0, 2))

		biomasa[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"peso_promedio_kg": float(peso_promedio_kg),
			"superficie": float(superficie),
			"biomasa_kg": float(biomasa_kg),
			"biomasa_ton": float(biomasa_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_biomasa_kg += biomasa_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"biomasa": biomasa,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"biomasa_kg": float(tot_biomasa_kg),
			"biomasa_ton": float(round(tot_biomasa_kg / 1000.0, 2)),
		},
	}


def calcular_lechuguilla(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Lechuguilla (Agave lechuguilla).
	Con estadios. Dos análisis paralelos: adulto Ixtle 50%
	y juvenil plántula 30%. Biomasa calculada con fórmulas
	exponenciales de cogollo y penca verde."""
	posibilidad_adulto_pct = int(params.get("posibilidad_adulto_pct", 50) or 50)
	posibilidad_juvenil_pct = int(params.get("posibilidad_juvenil_pct", 30) or 30)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	acumulado = {
		"adulto": defaultdict(lambda: {"ind_totales": 0, "sitios": set(), "cogollo": [], "peso_total": []}),
		"juvenil": defaultdict(lambda: {"ind_totales": 0, "sitios": set(), "cogollo": [], "peso_total": []}),
		"renuevo": defaultdict(lambda: {"ind_totales": 0, "sitios": set(), "cogollo": [], "peso_total": []}),
	}

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue

		estadio_raw = str(reg.get("estadio", "")).strip().lower()
		if estadio_raw in ("adulto", "aprovechable"):
			estadio = "adulto"
		elif estadio_raw == "juvenil":
			estadio = "juvenil"
		elif estadio_raw == "renuevo":
			estadio = "renuevo"
		else:
			continue

		acumulado[estadio][nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)

		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[estadio][nombre_rodal]["sitios"].add(str(sitio).strip())

		cob_ns = _to_float(reg.get("cob_ns", 0.0), 0.0)
		cob_eo = _to_float(reg.get("cob_eo", 0.0), 0.0)
		alt_prom = _to_float(reg.get("alt_prom", 0.0), 0.0)
		cob_prom_directo = _to_float(reg.get("cob_prom", 0.0), 0.0)
		if cob_prom_directo > 0:
			cob_prom = cob_prom_directo
		elif cob_ns > 0 and cob_eo > 0:
			cob_prom = (cob_ns + cob_eo) / 2.0
		else:
			cob_prom = 0.0

		cogollo_verde_kg = 0.0
		penca_verde_kg = 0.0
		peso_total_kg = 0.0
		if cob_prom > 0 and alt_prom > 0:
			try:
				factor = cob_prom * alt_prom
				cogollo_verde_kg = math.exp(-9.96634 + 1.053913 * math.log(factor))
				penca_verde_kg = math.exp(-9.08448 + 1.19961 * math.log(factor))
				peso_total_kg = cogollo_verde_kg + penca_verde_kg
			except Exception:
				cogollo_verde_kg = 0.0
				penca_verde_kg = 0.0
				peso_total_kg = 0.0

		acumulado[estadio][nombre_rodal]["cogollo"].append(float(cogollo_verde_kg))
		acumulado[estadio][nombre_rodal]["peso_total"].append(float(peso_total_kg))

	rodales_nombres = set(rodal_superficie.keys())
	for est in ("adulto", "juvenil", "renuevo"):
		rodales_nombres.update(acumulado[est].keys())
	rodales_nombres = sorted(rodales_nombres)

	datos_rodal = {"adulto": {}, "juvenil": {}, "renuevo": {}}
	base_por_rodal = {}

	for nombre_rodal in rodales_nombres:
		prom_sitio_por_estadio = {}
		prom_ha_por_estadio = {}
		for est in ("adulto", "juvenil", "renuevo"):
			ind_totales = acumulado[est][nombre_rodal]["ind_totales"]
			n_sitios = len(acumulado[est][nombre_rodal]["sitios"])
			ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
			ind_prom_redondeado = math.floor(ind_prom_sitio)

			datos_rodal[est][nombre_rodal] = {
				"ind_totales": int(ind_totales),
				"ind_prom_sitio": float(ind_prom_sitio),
				"ind_prom_redondeado": int(ind_prom_redondeado),
			}

			prom_sitio_por_estadio[est] = int(ind_prom_redondeado)
			prom_ha_por_estadio[est] = int(ind_prom_redondeado * factor_ha)

		total_prom_sitio = (
			prom_sitio_por_estadio["adulto"]
			+ prom_sitio_por_estadio["juvenil"]
			+ prom_sitio_por_estadio["renuevo"]
		)
		total_prom_ha = (
			prom_ha_por_estadio["adulto"]
			+ prom_ha_por_estadio["juvenil"]
			+ prom_ha_por_estadio["renuevo"]
		)

		pct_adulto = (prom_ha_por_estadio["adulto"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_juvenil = (prom_ha_por_estadio["juvenil"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_renuevo = (prom_ha_por_estadio["renuevo"] / total_prom_ha * 100.0) if total_prom_ha else 0.0

		adulto_cogollo_vals = acumulado["adulto"][nombre_rodal]["cogollo"]
		juvenil_peso_vals = acumulado["juvenil"][nombre_rodal]["peso_total"]
		cogollo_verde_prom_kg = (
			sum(adulto_cogollo_vals) / len(adulto_cogollo_vals)
			if adulto_cogollo_vals else 0.0
		)
		peso_total_prom_kg = (
			sum(juvenil_peso_vals) / len(juvenil_peso_vals)
			if juvenil_peso_vals else 0.0
		)

		base_por_rodal[nombre_rodal] = {
			"prom_sitio": prom_sitio_por_estadio,
			"prom_ha": prom_ha_por_estadio,
			"pct": {
				"adulto": float(round(pct_adulto, 2)),
				"juvenil": float(round(pct_juvenil, 2)),
				"renuevo": float(round(pct_renuevo, 2)),
			},
			"total": {
				"prom_sitio": int(total_prom_sitio),
				"prom_ha": int(total_prom_ha),
			},
			"superficie": float(rodal_superficie.get(nombre_rodal, 0.0)),
			"cogollo_verde_prom_kg": float(cogollo_verde_prom_kg),
			"peso_total_prom_kg": float(peso_total_prom_kg),
		}

	adulto_analisis = {}
	adulto_planta_aprovechable = {}
	adulto_biomasa = {}
	adulto_tot_superficie = 0.0
	adulto_tot_total_plantas = 0
	adulto_tot_posibilidad_plantas = 0
	adulto_tot_biomasa_verde_kg = 0.0

	juvenil_analisis = {}
	juvenil_planta_aprovechable = {}
	juvenil_biomasa = {}
	juvenil_tot_superficie = 0.0
	juvenil_tot_total_plantas = 0
	juvenil_tot_posibilidad_plantas = 0
	juvenil_tot_biomasa_aprov_kg = 0.0

	for nombre_rodal in rodales_nombres:
		base = base_por_rodal[nombre_rodal]
		prom_sitio = base["prom_sitio"]
		prom_ha = base["prom_ha"]
		pct = base["pct"]
		superficie = base["superficie"]

		adulto_posibilidad_ha = math.floor(prom_ha["adulto"] * posibilidad_adulto_pct / 100.0)
		adulto_analisis[nombre_rodal] = {
			"aprovechable": {
				"prom_sitio": int(prom_sitio["adulto"]),
				"prom_ha": int(prom_ha["adulto"]),
				"pct": float(pct["adulto"]),
				"posibilidad_ha": int(adulto_posibilidad_ha),
			},
			"juvenil": {
				"prom_sitio": int(prom_sitio["juvenil"]),
				"prom_ha": int(prom_ha["juvenil"]),
				"pct": float(pct["juvenil"]),
			},
			"renuevo": {
				"prom_sitio": int(prom_sitio["renuevo"]),
				"prom_ha": int(prom_ha["renuevo"]),
				"pct": float(pct["renuevo"]),
			},
			"total": {
				"prom_sitio": int(base["total"]["prom_sitio"]),
				"prom_ha": int(base["total"]["prom_ha"]),
			},
		}

		adulto_plantas_ha = int(prom_ha["adulto"])
		adulto_total_plantas = math.floor(adulto_plantas_ha * superficie)
		adulto_posibilidad_plantas = math.floor(adulto_total_plantas * posibilidad_adulto_pct / 100.0)
		adulto_planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(adulto_plantas_ha),
			"superficie": float(superficie),
			"total_plantas": int(adulto_total_plantas),
			"posibilidad_plantas": int(adulto_posibilidad_plantas),
		}

		cogollo_verde_prom_kg = base["cogollo_verde_prom_kg"]
		cogollo_verde_redondeado = math.floor(cogollo_verde_prom_kg)
		biomasa_verde_kg = float(math.floor(adulto_posibilidad_plantas * cogollo_verde_redondeado))
		biomasa_verde_ton = float(round(biomasa_verde_kg / 1000.0, 2))
		posibilidad_seco_ton = float(round(biomasa_verde_ton * 0.10, 2))
		adulto_biomasa[nombre_rodal] = {
			"total_plantas": int(adulto_total_plantas),
			"posibilidad_plantas": int(adulto_posibilidad_plantas),
			"cogollo_verde_prom_kg": float(cogollo_verde_prom_kg),
			"cogollo_verde_redondeado": int(cogollo_verde_redondeado),
			"superficie": float(superficie),
			"biomasa_verde_kg": float(biomasa_verde_kg),
			"biomasa_verde_ton": float(biomasa_verde_ton),
			"posibilidad_seco_ton": float(posibilidad_seco_ton),
			"desglose_ton": float(biomasa_verde_ton),
		}

		adulto_tot_superficie += superficie
		adulto_tot_total_plantas += adulto_total_plantas
		adulto_tot_posibilidad_plantas += adulto_posibilidad_plantas
		adulto_tot_biomasa_verde_kg += biomasa_verde_kg

		juvenil_posibilidad_ha = math.floor(prom_ha["juvenil"] * posibilidad_juvenil_pct / 100.0)
		juvenil_analisis[nombre_rodal] = {
			"adulto": {
				"prom_sitio": int(prom_sitio["adulto"]),
				"prom_ha": int(prom_ha["adulto"]),
				"pct": float(pct["adulto"]),
			},
			"aprovechable": {
				"prom_sitio": int(prom_sitio["juvenil"]),
				"prom_ha": int(prom_ha["juvenil"]),
				"pct": float(pct["juvenil"]),
				"posibilidad_ha": int(juvenil_posibilidad_ha),
			},
			"renuevo": {
				"prom_sitio": int(prom_sitio["renuevo"]),
				"prom_ha": int(prom_ha["renuevo"]),
				"pct": float(pct["renuevo"]),
			},
			"total": {
				"prom_sitio": int(base["total"]["prom_sitio"]),
				"prom_ha": int(base["total"]["prom_ha"]),
			},
		}

		juvenil_plantas_ha = int(prom_ha["juvenil"])
		juvenil_total_plantas = math.floor(juvenil_plantas_ha * superficie)
		juvenil_posibilidad_plantas = math.floor(juvenil_total_plantas * posibilidad_juvenil_pct / 100.0)
		juvenil_planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(juvenil_plantas_ha),
			"superficie": float(superficie),
			"total_plantas": int(juvenil_total_plantas),
			"posibilidad_plantas": int(juvenil_posibilidad_plantas),
		}

		peso_total_prom_kg = base["peso_total_prom_kg"]
		peso_total_redondeado = math.floor(peso_total_prom_kg)
		biomasa_aprov_kg = float(math.floor(juvenil_posibilidad_plantas * peso_total_redondeado))
		biomasa_aprov_ton = float(round(biomasa_aprov_kg / 1000.0, 2))
		juvenil_biomasa[nombre_rodal] = {
			"total_plantas": int(juvenil_total_plantas),
			"posibilidad_plantas": int(juvenil_posibilidad_plantas),
			"peso_total_prom_kg": float(peso_total_prom_kg),
			"peso_total_redondeado": int(peso_total_redondeado),
			"superficie": float(superficie),
			"biomasa_aprov_kg": float(biomasa_aprov_kg),
			"biomasa_aprov_ton": float(biomasa_aprov_ton),
			"desglose_ton": float(biomasa_aprov_ton),
		}

		juvenil_tot_superficie += superficie
		juvenil_tot_total_plantas += juvenil_total_plantas
		juvenil_tot_posibilidad_plantas += juvenil_posibilidad_plantas
		juvenil_tot_biomasa_aprov_kg += biomasa_aprov_kg

	adulto_tot_biomasa_verde_ton = float(round(adulto_tot_biomasa_verde_kg / 1000.0, 2))
	adulto_tot_posibilidad_seco_ton = float(round(adulto_tot_biomasa_verde_ton * 0.10, 2))

	return {
		"adulto": {
			"datos_rodal": datos_rodal,
			"analisis": adulto_analisis,
			"planta_aprovechable": adulto_planta_aprovechable,
			"biomasa": adulto_biomasa,
			"totales": {
				"superficie": float(adulto_tot_superficie),
				"total_plantas": int(adulto_tot_total_plantas),
				"posibilidad_plantas": int(adulto_tot_posibilidad_plantas),
				"biomasa_verde_kg": float(adulto_tot_biomasa_verde_kg),
				"biomasa_verde_ton": float(adulto_tot_biomasa_verde_ton),
				"posibilidad_seco_ton": float(adulto_tot_posibilidad_seco_ton),
			},
		},
		"juvenil": {
			"datos_rodal": datos_rodal,
			"analisis": juvenil_analisis,
			"planta_aprovechable": juvenil_planta_aprovechable,
			"biomasa": juvenil_biomasa,
			"totales": {
				"superficie": float(juvenil_tot_superficie),
				"total_plantas": int(juvenil_tot_total_plantas),
				"posibilidad_plantas": int(juvenil_tot_posibilidad_plantas),
				"biomasa_aprov_kg": float(juvenil_tot_biomasa_aprov_kg),
				"biomasa_aprov_ton": float(round(juvenil_tot_biomasa_aprov_kg / 1000.0, 2)),
			},
		},
	}


def calcular_maguey_aspero(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Maguey áspero (Agave asperrima).
	Con estadios. Aprovechamiento sobre juveniles.
	Biomasa con peso manual. Posibilidad 70%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 70) or 70)
	peso_promedio_kg = float(params.get("peso_promedio_kg", 0.0) or 0.0)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	acumulado = {
		"adulto": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"juvenil": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"renuevo": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
	}

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue
		estadio_raw = str(reg.get("estadio", "")).strip().lower()
		if estadio_raw in ("adulto", "aprovechable"):
			estadio = "adulto"
		elif estadio_raw == "juvenil":
			estadio = "juvenil"
		elif estadio_raw == "renuevo":
			estadio = "renuevo"
		else:
			continue

		acumulado[estadio][nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)
		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[estadio][nombre_rodal]["sitios"].add(str(sitio).strip())

	rodales_nombres = set(rodal_superficie.keys())
	for est in ("adulto", "juvenil", "renuevo"):
		rodales_nombres.update(acumulado[est].keys())
	rodales_nombres = sorted(rodales_nombres)

	datos_rodal = {"adulto": {}, "juvenil": {}, "renuevo": {}}
	analisis = {}
	planta_aprovechable = {}
	biomasa = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_biomasa_kg = 0.0

	for nombre_rodal in rodales_nombres:
		prom_ha_por_estadio = {}
		prom_sitio_por_estadio = {}

		for est in ("adulto", "juvenil", "renuevo"):
			ind_totales = acumulado[est][nombre_rodal]["ind_totales"]
			n_sitios = len(acumulado[est][nombre_rodal]["sitios"])
			ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
			ind_prom_redondeado = math.floor(ind_prom_sitio)

			datos_rodal[est][nombre_rodal] = {
				"ind_totales": int(ind_totales),
				"ind_prom_sitio": float(ind_prom_sitio),
				"ind_prom_redondeado": int(ind_prom_redondeado),
			}

			prom_sitio_por_estadio[est] = int(ind_prom_redondeado)
			prom_ha_por_estadio[est] = int(ind_prom_redondeado * factor_ha)

		total_prom_sitio = (
			prom_sitio_por_estadio["adulto"]
			+ prom_sitio_por_estadio["juvenil"]
			+ prom_sitio_por_estadio["renuevo"]
		)
		total_prom_ha = (
			prom_ha_por_estadio["adulto"]
			+ prom_ha_por_estadio["juvenil"]
			+ prom_ha_por_estadio["renuevo"]
		)

		pct_adulto = (prom_ha_por_estadio["adulto"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_juvenil = (prom_ha_por_estadio["juvenil"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_renuevo = (prom_ha_por_estadio["renuevo"] / total_prom_ha * 100.0) if total_prom_ha else 0.0

		posibilidad_ha = math.floor(prom_ha_por_estadio["juvenil"] * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"adulto": {
				"prom_sitio": int(prom_sitio_por_estadio["adulto"]),
				"prom_ha": int(prom_ha_por_estadio["adulto"]),
				"pct": float(round(pct_adulto, 2)),
			},
			"aprovechable": {
				"prom_sitio": int(prom_sitio_por_estadio["juvenil"]),
				"prom_ha": int(prom_ha_por_estadio["juvenil"]),
				"pct": float(round(pct_juvenil, 2)),
				"posibilidad_ha": int(posibilidad_ha),
			},
			"renuevo": {
				"prom_sitio": int(prom_sitio_por_estadio["renuevo"]),
				"prom_ha": int(prom_ha_por_estadio["renuevo"]),
				"pct": float(round(pct_renuevo, 2)),
			},
			"total": {
				"prom_sitio": int(total_prom_sitio),
				"prom_ha": int(total_prom_ha),
			},
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_aprov_ha = int(prom_ha_por_estadio["juvenil"])
		total_plantas = math.floor(plantas_aprov_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_aprov_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		biomasa_kg = float(math.floor(posibilidad_plantas * peso_promedio_kg))
		biomasa_ton = float(round(biomasa_kg / 1000.0, 2))

		biomasa[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"peso_promedio_kg": float(peso_promedio_kg),
			"superficie": float(superficie),
			"biomasa_kg": float(biomasa_kg),
			"biomasa_ton": float(biomasa_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_biomasa_kg += biomasa_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"biomasa": biomasa,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"biomasa_kg": float(tot_biomasa_kg),
			"biomasa_ton": float(round(tot_biomasa_kg / 1000.0, 2)),
		},
	}


def calcular_maguey_liso(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Maguey liso (Agave salmiana).
	Con estadios. Aprovechamiento sobre juveniles.
	Biomasa con peso manual. Posibilidad 70%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 70) or 70)
	peso_promedio_kg = float(params.get("peso_promedio_kg", 0.0) or 0.0)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	acumulado = {
		"adulto": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"juvenil": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"renuevo": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
	}

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue
		estadio_raw = str(reg.get("estadio", "")).strip().lower()
		if estadio_raw in ("adulto", "aprovechable"):
			estadio = "adulto"
		elif estadio_raw == "juvenil":
			estadio = "juvenil"
		elif estadio_raw == "renuevo":
			estadio = "renuevo"
		else:
			continue

		acumulado[estadio][nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)
		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[estadio][nombre_rodal]["sitios"].add(str(sitio).strip())

	rodales_nombres = set(rodal_superficie.keys())
	for est in ("adulto", "juvenil", "renuevo"):
		rodales_nombres.update(acumulado[est].keys())
	rodales_nombres = sorted(rodales_nombres)

	datos_rodal = {"adulto": {}, "juvenil": {}, "renuevo": {}}
	analisis = {}
	planta_aprovechable = {}
	biomasa = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_biomasa_kg = 0.0

	for nombre_rodal in rodales_nombres:
		prom_ha_por_estadio = {}
		prom_sitio_por_estadio = {}

		for est in ("adulto", "juvenil", "renuevo"):
			ind_totales = acumulado[est][nombre_rodal]["ind_totales"]
			n_sitios = len(acumulado[est][nombre_rodal]["sitios"])
			ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
			ind_prom_redondeado = math.floor(ind_prom_sitio)

			datos_rodal[est][nombre_rodal] = {
				"ind_totales": int(ind_totales),
				"ind_prom_sitio": float(ind_prom_sitio),
				"ind_prom_redondeado": int(ind_prom_redondeado),
			}

			prom_sitio_por_estadio[est] = int(ind_prom_redondeado)
			prom_ha_por_estadio[est] = int(ind_prom_redondeado * factor_ha)

		total_prom_sitio = (
			prom_sitio_por_estadio["adulto"]
			+ prom_sitio_por_estadio["juvenil"]
			+ prom_sitio_por_estadio["renuevo"]
		)
		total_prom_ha = (
			prom_ha_por_estadio["adulto"]
			+ prom_ha_por_estadio["juvenil"]
			+ prom_ha_por_estadio["renuevo"]
		)

		pct_adulto = (prom_ha_por_estadio["adulto"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_juvenil = (prom_ha_por_estadio["juvenil"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_renuevo = (prom_ha_por_estadio["renuevo"] / total_prom_ha * 100.0) if total_prom_ha else 0.0

		posibilidad_ha = math.floor(prom_ha_por_estadio["juvenil"] * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"adulto": {
				"prom_sitio": int(prom_sitio_por_estadio["adulto"]),
				"prom_ha": int(prom_ha_por_estadio["adulto"]),
				"pct": float(round(pct_adulto, 2)),
			},
			"aprovechable": {
				"prom_sitio": int(prom_sitio_por_estadio["juvenil"]),
				"prom_ha": int(prom_ha_por_estadio["juvenil"]),
				"pct": float(round(pct_juvenil, 2)),
				"posibilidad_ha": int(posibilidad_ha),
			},
			"renuevo": {
				"prom_sitio": int(prom_sitio_por_estadio["renuevo"]),
				"prom_ha": int(prom_ha_por_estadio["renuevo"]),
				"pct": float(round(pct_renuevo, 2)),
			},
			"total": {
				"prom_sitio": int(total_prom_sitio),
				"prom_ha": int(total_prom_ha),
			},
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_aprov_ha = int(prom_ha_por_estadio["juvenil"])
		total_plantas = math.floor(plantas_aprov_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_aprov_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		biomasa_kg = float(math.floor(posibilidad_plantas * peso_promedio_kg))
		biomasa_ton = float(round(biomasa_kg / 1000.0, 2))

		biomasa[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"peso_promedio_kg": float(peso_promedio_kg),
			"superficie": float(superficie),
			"biomasa_kg": float(biomasa_kg),
			"biomasa_ton": float(biomasa_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_biomasa_kg += biomasa_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"biomasa": biomasa,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"biomasa_kg": float(tot_biomasa_kg),
			"biomasa_ton": float(round(tot_biomasa_kg / 1000.0, 2)),
		},
	}


def calcular_mariola(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Mariola (Parthenium incanum).
	Con estadios. Biomasa con peso manual por planta.
	Posibilidad 10%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 10) or 10)
	peso_promedio_kg = float(params.get("peso_promedio_kg", 0.0) or 0.0)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	# Paso A: agregar por rodal y estadio
	acumulado = {
		"adulto": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"juvenil": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"renuevo": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
	}

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue
		estadio_raw = str(reg.get("estadio", "")).strip().lower()
		if estadio_raw in ("adulto", "aprovechable"):
			estadio = "adulto"
		elif estadio_raw == "juvenil":
			estadio = "juvenil"
		elif estadio_raw == "renuevo":
			estadio = "renuevo"
		else:
			continue

		acumulado[estadio][nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)
		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[estadio][nombre_rodal]["sitios"].add(str(sitio).strip())

	rodales_nombres = set(rodal_superficie.keys())
	for est in ("adulto", "juvenil", "renuevo"):
		rodales_nombres.update(acumulado[est].keys())
	rodales_nombres = sorted(rodales_nombres)

	datos_rodal = {"adulto": {}, "juvenil": {}, "renuevo": {}}
	analisis = {}
	planta_aprovechable = {}
	biomasa = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_biomasa_kg = 0.0

	for nombre_rodal in rodales_nombres:
		prom_ha_por_estadio = {}
		prom_sitio_por_estadio = {}

		for est in ("adulto", "juvenil", "renuevo"):
			ind_totales = acumulado[est][nombre_rodal]["ind_totales"]
			n_sitios = len(acumulado[est][nombre_rodal]["sitios"])
			ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
			ind_prom_redondeado = math.floor(ind_prom_sitio)

			datos_rodal[est][nombre_rodal] = {
				"ind_totales": int(ind_totales),
				"ind_prom_sitio": float(ind_prom_sitio),
				"ind_prom_redondeado": int(ind_prom_redondeado),
			}

			prom_sitio_por_estadio[est] = int(ind_prom_redondeado)
			prom_ha_por_estadio[est] = int(ind_prom_redondeado * factor_ha)

		total_prom_sitio = (
			prom_sitio_por_estadio["adulto"]
			+ prom_sitio_por_estadio["juvenil"]
			+ prom_sitio_por_estadio["renuevo"]
		)
		total_prom_ha = (
			prom_ha_por_estadio["adulto"]
			+ prom_ha_por_estadio["juvenil"]
			+ prom_ha_por_estadio["renuevo"]
		)

		pct_adulto = (prom_ha_por_estadio["adulto"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_juvenil = (prom_ha_por_estadio["juvenil"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_renuevo = (prom_ha_por_estadio["renuevo"] / total_prom_ha * 100.0) if total_prom_ha else 0.0

		posibilidad_ha = math.floor(prom_ha_por_estadio["adulto"] * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"aprovechable": {
				"prom_sitio": int(prom_sitio_por_estadio["adulto"]),
				"prom_ha": int(prom_ha_por_estadio["adulto"]),
				"pct": float(round(pct_adulto, 2)),
				"posibilidad_ha": int(posibilidad_ha),
			},
			"juvenil": {
				"prom_sitio": int(prom_sitio_por_estadio["juvenil"]),
				"prom_ha": int(prom_ha_por_estadio["juvenil"]),
				"pct": float(round(pct_juvenil, 2)),
			},
			"renuevo": {
				"prom_sitio": int(prom_sitio_por_estadio["renuevo"]),
				"prom_ha": int(prom_ha_por_estadio["renuevo"]),
				"pct": float(round(pct_renuevo, 2)),
			},
			"total": {
				"prom_sitio": int(total_prom_sitio),
				"prom_ha": int(total_prom_ha),
			},
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_aprov_ha = int(prom_ha_por_estadio["adulto"])
		total_plantas = math.floor(plantas_aprov_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_aprov_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		biomasa_kg = float(math.floor(posibilidad_plantas * peso_promedio_kg))
		biomasa_ton = float(round(biomasa_kg / 1000.0, 2))

		biomasa[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"peso_promedio_kg": float(peso_promedio_kg),
			"superficie": float(superficie),
			"biomasa_kg": float(biomasa_kg),
			"biomasa_ton": float(biomasa_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_biomasa_kg += biomasa_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"biomasa": biomasa,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"biomasa_kg": float(tot_biomasa_kg),
			"biomasa_ton": float(round(tot_biomasa_kg / 1000.0, 2)),
		},
	}


def calcular_nopal_rastrero(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Nopal rastrero (Opuntia rastrera).
	Con estadios. Tres parámetros: posibilidad plantas adultas 70%,
	peso por raqueta manual, posibilidad raquetas 15%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 70) or 70)
	peso_raqueta_kg = float(params.get("peso_raqueta_kg", 0.437) or 0.437)
	posibilidad_raquetas_pct = int(params.get("posibilidad_raquetas_pct", 15) or 15)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	# Paso A: datos_rodal por estadio + promedios de raquetas
	acumulado = {
		"adulto": defaultdict(lambda: {"ind_totales": 0, "sitios": set(), "raquetas": []}),
		"juvenil": defaultdict(lambda: {"ind_totales": 0, "sitios": set(), "raquetas": []}),
		"renuevo": defaultdict(lambda: {"ind_totales": 0, "sitios": set(), "raquetas": []}),
	}

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue

		estadio_raw = str(reg.get("estadio", "")).strip().lower()
		if estadio_raw in ("adulto", "aprovechable"):
			estadio = "adulto"
		elif estadio_raw == "juvenil":
			estadio = "juvenil"
		elif estadio_raw == "renuevo":
			estadio = "renuevo"
		else:
			continue

		acumulado[estadio][nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)

		sitio_raw = reg.get("sitio", None)
		sitio = str(sitio_raw).strip() if sitio_raw is not None else ""
		if sitio:
			acumulado[estadio][nombre_rodal]["sitios"].add(sitio)

		raquetas_1 = _to_float(reg.get("cladodios", None), None)
		raquetas_2 = _to_float(reg.get("no_raquetas", None), None)
		raquetas_val = raquetas_1 if raquetas_1 is not None else raquetas_2
		if raquetas_val is None:
			raquetas_val = 0.0
		acumulado[estadio][nombre_rodal]["raquetas"].append(float(raquetas_val))

	rodales_nombres = set(rodal_superficie.keys())
	for est in ("adulto", "juvenil", "renuevo"):
		rodales_nombres.update(acumulado[est].keys())
	rodales_nombres = sorted(rodales_nombres)

	datos_rodal = {"adulto": {}, "juvenil": {}, "renuevo": {}}
	analisis = {}
	planta_aprovechable = {}
	raquetas_aprovechables = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_raquetas_aprovechar = 0
	tot_biomasa_aprov_kg = 0.0

	for nombre_rodal in rodales_nombres:
		prom_sitio_por_estadio = {}
		prom_ha_por_estadio = {}
		raquetas_prom_por_estadio = {}
		raquetas_aprov_por_estadio = {}

		for est in ("adulto", "juvenil", "renuevo"):
			ind_totales = acumulado[est][nombre_rodal]["ind_totales"]
			n_sitios = len(acumulado[est][nombre_rodal]["sitios"])
			ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
			ind_prom_redondeado = math.floor(ind_prom_sitio)

			raquetas_vals = acumulado[est][nombre_rodal]["raquetas"]
			raquetas_prom_sitio = (sum(raquetas_vals) / len(raquetas_vals)) if raquetas_vals else 0.0
			raquetas_prom_redondeado = math.floor(raquetas_prom_sitio)
			raquetas_aprovechar_planta = math.floor(
				raquetas_prom_redondeado * posibilidad_raquetas_pct / 100.0
			)

			datos_rodal[est][nombre_rodal] = {
				"ind_totales": int(ind_totales),
				"ind_prom_sitio": float(ind_prom_sitio),
				"ind_prom_redondeado": int(ind_prom_redondeado),
				"raquetas_prom_sitio": float(raquetas_prom_sitio),
				"raquetas_prom_redondeado": int(raquetas_prom_redondeado),
			}

			prom_sitio_por_estadio[est] = int(ind_prom_redondeado)
			prom_ha_por_estadio[est] = int(ind_prom_redondeado * factor_ha)
			raquetas_prom_por_estadio[est] = int(raquetas_prom_redondeado)
			raquetas_aprov_por_estadio[est] = int(raquetas_aprovechar_planta)

		# Paso B: analisis por rodal con matriz de 4 sub-columnas
		total_prom_sitio = (
			prom_sitio_por_estadio["adulto"]
			+ prom_sitio_por_estadio["juvenil"]
			+ prom_sitio_por_estadio["renuevo"]
		)
		total_prom_ha = (
			prom_ha_por_estadio["adulto"]
			+ prom_ha_por_estadio["juvenil"]
			+ prom_ha_por_estadio["renuevo"]
		)

		pct_adulto = (prom_ha_por_estadio["adulto"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_juvenil = (prom_ha_por_estadio["juvenil"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_renuevo = (prom_ha_por_estadio["renuevo"] / total_prom_ha * 100.0) if total_prom_ha else 0.0

		posibilidad_ha = math.floor(prom_ha_por_estadio["adulto"] * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"aprovechable": {
				"prom_sitio": int(prom_sitio_por_estadio["adulto"]),
				"prom_ha": int(prom_ha_por_estadio["adulto"]),
				"pct": float(round(pct_adulto, 2)),
				"posibilidad_ha": int(posibilidad_ha),
				"prom_raquetas_planta": int(raquetas_prom_por_estadio["adulto"]),
				"raquetas_aprovechar_planta": int(raquetas_aprov_por_estadio["adulto"]),
			},
			"juvenil": {
				"prom_sitio": int(prom_sitio_por_estadio["juvenil"]),
				"prom_ha": int(prom_ha_por_estadio["juvenil"]),
				"pct": float(round(pct_juvenil, 2)),
				"prom_raquetas_planta": int(raquetas_prom_por_estadio["juvenil"]),
				"raquetas_aprovechar_planta": int(raquetas_aprov_por_estadio["juvenil"]),
			},
			"renuevo": {
				"prom_sitio": int(prom_sitio_por_estadio["renuevo"]),
				"prom_ha": int(prom_ha_por_estadio["renuevo"]),
				"pct": float(round(pct_renuevo, 2)),
				"prom_raquetas_planta": int(raquetas_prom_por_estadio["renuevo"]),
				"raquetas_aprovechar_planta": int(raquetas_aprov_por_estadio["renuevo"]),
			},
			"total": {
				"prom_sitio": int(total_prom_sitio),
				"prom_ha": int(total_prom_ha),
			},
		}

		# Paso C: planta_aprovechable (adulto/aprovechable)
		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_ha = int(prom_ha_por_estadio["adulto"])
		total_plantas = math.floor(plantas_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		# Paso D: raquetas_aprovechables
		raquetas_aprovechar_planta = analisis[nombre_rodal]["aprovechable"]["raquetas_aprovechar_planta"]
		raquetas_aprovechar = math.floor(posibilidad_plantas * raquetas_aprovechar_planta)
		biomasa_aprov_kg = float(round(raquetas_aprovechar * peso_raqueta_kg, 2))
		biomasa_aprov_ton = float(round(biomasa_aprov_kg / 1000.0, 2))

		raquetas_aprovechables[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"superficie": float(superficie),
			"raquetas_aprovechar": int(raquetas_aprovechar),
			"peso_raqueta_kg": float(peso_raqueta_kg),
			"biomasa_aprov_kg": float(biomasa_aprov_kg),
			"biomasa_aprov_ton": float(biomasa_aprov_ton),
			"desglose_ton": float(biomasa_aprov_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_raquetas_aprovechar += raquetas_aprovechar
		tot_biomasa_aprov_kg += biomasa_aprov_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"raquetas_aprovechables": raquetas_aprovechables,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"raquetas_aprovechar": int(tot_raquetas_aprovechar),
			"biomasa_aprov_kg": float(tot_biomasa_aprov_kg),
			"biomasa_aprov_ton": float(round(tot_biomasa_aprov_kg / 1000.0, 2)),
		},
	}


def calcular_oregano(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Orégano (Lippia graveolens).
	Con estadios. Biomasa calculada con fórmulas exponenciales
	de hoja seca y ramilla seca. Posibilidad 80%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 80) or 80)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	acumulado = {
		"adulto": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"juvenil": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
		"renuevo": defaultdict(lambda: {"ind_totales": 0, "sitios": set()}),
	}
	peso_registros_adulto = defaultdict(list)

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue

		estadio_raw = str(reg.get("estadio", "")).strip().lower()
		if estadio_raw in ("adulto", "aprovechable"):
			estadio = "adulto"
		elif estadio_raw == "juvenil":
			estadio = "juvenil"
		elif estadio_raw == "renuevo":
			estadio = "renuevo"
		else:
			continue

		num_indv = _to_int(reg.get("num_indv", 0), 0)
		acumulado[estadio][nombre_rodal]["ind_totales"] += num_indv

		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[estadio][nombre_rodal]["sitios"].add(str(sitio).strip())

		cob_ns = _to_float(reg.get("cob_ns", 0.0), 0.0)
		cob_eo = _to_float(reg.get("cob_eo", 0.0), 0.0)
		alt_prom = _to_float(reg.get("alt_prom", 0.0), 0.0)
		cob_prom_directo = _to_float(reg.get("cob_prom", 0.0), 0.0)
		if cob_prom_directo > 0:
			cob_prom = cob_prom_directo
		elif cob_ns > 0 and cob_eo > 0:
			cob_prom = (cob_ns + cob_eo) / 2.0
		else:
			cob_prom = 0.0

		peso_total_kg = 0.0
		if cob_prom > 0 and alt_prom > 0:
			try:
				hoja_seca_kg = math.exp(-12.0215 + (1.000976 * math.log(cob_prom)))
				ramilla_seca_kg = math.exp(-11.2858 + (2.254145 * math.log(cob_prom * alt_prom)))
				peso_total_kg = hoja_seca_kg + ramilla_seca_kg
			except Exception:
				peso_total_kg = 0.0

		if estadio == "adulto":
			peso_registros_adulto[nombre_rodal].append(float(peso_total_kg))

	rodales_nombres = set(rodal_superficie.keys())
	for est in ("adulto", "juvenil", "renuevo"):
		rodales_nombres.update(acumulado[est].keys())
	rodales_nombres = sorted(rodales_nombres)

	datos_rodal = {"adulto": {}, "juvenil": {}, "renuevo": {}}
	analisis = {}
	planta_aprovechable = {}
	biomasa = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_biomasa_aprov_kg = 0.0

	for nombre_rodal in rodales_nombres:
		prom_ha_por_estadio = {}
		prom_sitio_por_estadio = {}

		for est in ("adulto", "juvenil", "renuevo"):
			ind_totales = acumulado[est][nombre_rodal]["ind_totales"]
			n_sitios = len(acumulado[est][nombre_rodal]["sitios"])
			ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
			ind_prom_redondeado = math.floor(ind_prom_sitio)

			datos_rodal[est][nombre_rodal] = {
				"ind_totales": int(ind_totales),
				"ind_prom_sitio": float(ind_prom_sitio),
				"ind_prom_redondeado": int(ind_prom_redondeado),
			}

			prom_sitio_por_estadio[est] = int(ind_prom_redondeado)
			prom_ha_por_estadio[est] = int(ind_prom_redondeado * factor_ha)

		total_prom_sitio = (
			prom_sitio_por_estadio["adulto"]
			+ prom_sitio_por_estadio["juvenil"]
			+ prom_sitio_por_estadio["renuevo"]
		)
		total_prom_ha = (
			prom_ha_por_estadio["adulto"]
			+ prom_ha_por_estadio["juvenil"]
			+ prom_ha_por_estadio["renuevo"]
		)

		pct_adulto = (prom_ha_por_estadio["adulto"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_juvenil = (prom_ha_por_estadio["juvenil"] / total_prom_ha * 100.0) if total_prom_ha else 0.0
		pct_renuevo = (prom_ha_por_estadio["renuevo"] / total_prom_ha * 100.0) if total_prom_ha else 0.0

		posibilidad_ha = math.floor(prom_ha_por_estadio["adulto"] * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"aprovechable": {
				"prom_sitio": int(prom_sitio_por_estadio["adulto"]),
				"prom_ha": int(prom_ha_por_estadio["adulto"]),
				"pct": float(round(pct_adulto, 2)),
				"posibilidad_ha": int(posibilidad_ha),
			},
			"juvenil": {
				"prom_sitio": int(prom_sitio_por_estadio["juvenil"]),
				"prom_ha": int(prom_ha_por_estadio["juvenil"]),
				"pct": float(round(pct_juvenil, 2)),
			},
			"renuevo": {
				"prom_sitio": int(prom_sitio_por_estadio["renuevo"]),
				"prom_ha": int(prom_ha_por_estadio["renuevo"]),
				"pct": float(round(pct_renuevo, 2)),
			},
			"total": {
				"prom_sitio": int(total_prom_sitio),
				"prom_ha": int(total_prom_ha),
			},
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_aprov_ha = int(prom_ha_por_estadio["adulto"])
		total_plantas = math.floor(plantas_aprov_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_aprov_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		adultos_peso = peso_registros_adulto.get(nombre_rodal, [])
		peso_prom_kg = (sum(adultos_peso) / len(adultos_peso)) if adultos_peso else 0.0
		peso_prom_redondeado = math.floor(peso_prom_kg)
		biomasa_aprov_kg = float(posibilidad_plantas * peso_prom_redondeado)
		biomasa_aprov_ton = float(round(biomasa_aprov_kg / 1000.0, 2))

		biomasa[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"peso_prom_kg": float(peso_prom_kg),
			"peso_prom_redondeado": int(peso_prom_redondeado),
			"superficie": float(superficie),
			"biomasa_aprov_kg": float(biomasa_aprov_kg),
			"biomasa_aprov_ton": float(biomasa_aprov_ton),
			"desglose_ton": float(biomasa_aprov_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_biomasa_aprov_kg += biomasa_aprov_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"biomasa": biomasa,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"biomasa_aprov_kg": float(tot_biomasa_aprov_kg),
			"biomasa_aprov_ton": float(round(tot_biomasa_aprov_kg / 1000.0, 2)),
		},
	}


def calcular_pino_pionero(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Pino piñonero (Pinus cembroides).
	Sin estadios. Estructura completamente diferente basada en conos,
	semillas y producción de semilla kg/ha.
	Dos posibilidades simultáneas: 80% año semillero,
	50% año no semillero."""
	SEMILLAS_POR_CONO = 10.3
	SEMILLAS_POR_KG = 3756.0

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	acumulado = defaultdict(lambda: {"ind_totales": 0, "sitios": set(), "sitio_conos": {}})

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue

		acumulado[nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)

		sitio = reg.get("sitio", None)
		if sitio in (None, ""):
			continue
		sitio_str = str(sitio).strip()
		acumulado[nombre_rodal]["sitios"].add(sitio_str)
		conos = _to_float(reg.get("conos", 0.0), 0.0)
		acumulado[nombre_rodal]["sitio_conos"][sitio_str] = (
			acumulado[nombre_rodal]["sitio_conos"].get(sitio_str, 0.0) + conos
		)

	rodales_nombres = sorted(set(rodal_superficie.keys()) | set(acumulado.keys()))

	datos_rodal = {"general": {}}
	analisis = {}
	planta_aprovechable = {}

	tot_superficie = 0.0
	tot_existencia_real_kg = 0.0
	tot_posibilidad_80_kg = 0.0
	tot_posibilidad_50_kg = 0.0

	for nombre_rodal in rodales_nombres:
		ind_totales = acumulado[nombre_rodal]["ind_totales"]
		sitios = acumulado[nombre_rodal]["sitios"]
		sitio_conos = acumulado[nombre_rodal]["sitio_conos"]

		n_sitios = len(sitios)
		ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
		ind_prom_redondeado = math.floor(ind_prom_sitio)

		n_semilleros = 0
		n_no_semilleros = 0
		total_conos_rodal = 0.0
		for _, conos_sitio in sitio_conos.items():
			total_conos_rodal += conos_sitio
			if conos_sitio > 0:
				n_semilleros += 1
			else:
				n_no_semilleros += 1

		conos_prom_arbol = (total_conos_rodal / n_semilleros) if n_semilleros > 0 else 0.0
		conos_prom_redondeado = math.floor(conos_prom_arbol)
		arbol_semillero_prom = (n_semilleros / n_sitios) if n_sitios > 0 else 0.0
		arbol_no_semillero_prom = (n_no_semilleros / n_sitios) if n_sitios > 0 else 0.0

		datos_rodal["general"][nombre_rodal] = {
			"ind_totales": int(ind_totales),
			"ind_prom_sitio": float(ind_prom_sitio),
			"ind_prom_redondeado": int(ind_prom_redondeado),
			"n_semilleros": int(n_semilleros),
			"n_no_semilleros": int(n_no_semilleros),
			"conos_prom_arbol": float(conos_prom_arbol),
			"conos_prom_redondeado": int(conos_prom_redondeado),
			"arbol_semillero_prom": float(arbol_semillero_prom),
			"arbol_no_semillero_prom": float(arbol_no_semillero_prom),
		}

		prom_pinos_sitio = int(ind_prom_redondeado)
		prom_pinos_ha = int(prom_pinos_sitio * factor_ha)
		prom_conos_sitio = int(conos_prom_redondeado)
		prod_prom_semilla_arbol = float(prom_conos_sitio * SEMILLAS_POR_CONO)
		kg_semilla_arbol = float(prod_prom_semilla_arbol / SEMILLAS_POR_KG)
		prod_semilla_kg_ha = float(kg_semilla_arbol * prom_pinos_ha)

		analisis[nombre_rodal] = {
			"prom_pinos_sitio": int(prom_pinos_sitio),
			"prom_pinos_ha": int(prom_pinos_ha),
			"prom_conos_sitio": int(prom_conos_sitio),
			"semillas_por_cono": float(SEMILLAS_POR_CONO),
			"semillas_por_kg": float(SEMILLAS_POR_KG),
			"prod_prom_semilla_arbol": float(prod_prom_semilla_arbol),
			"kg_semilla_arbol": float(kg_semilla_arbol),
			"prod_semilla_kg_ha": float(prod_semilla_kg_ha),
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		existencia_real_kg = float(prod_semilla_kg_ha * superficie)
		posibilidad_80_kg = float(existencia_real_kg * 0.80)
		posibilidad_50_kg = float(existencia_real_kg * 0.50)
		posibilidad_80_ton = float(round(posibilidad_80_kg / 1000.0, 3))
		posibilidad_50_ton = float(round(posibilidad_50_kg / 1000.0, 3))

		planta_aprovechable[nombre_rodal] = {
			"prom_pinos_ha": int(prom_pinos_ha),
			"prod_semilla_kg_ha": float(prod_semilla_kg_ha),
			"superficie": float(superficie),
			"existencia_real_kg": float(existencia_real_kg),
			"posibilidad_80_kg": float(posibilidad_80_kg),
			"posibilidad_50_kg": float(posibilidad_50_kg),
			"posibilidad_80_ton": float(posibilidad_80_ton),
			"posibilidad_50_ton": float(posibilidad_50_ton),
		}

		tot_superficie += superficie
		tot_existencia_real_kg += existencia_real_kg
		tot_posibilidad_80_kg += posibilidad_80_kg
		tot_posibilidad_50_kg += posibilidad_50_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"totales": {
			"superficie": float(tot_superficie),
			"existencia_real_kg": float(tot_existencia_real_kg),
			"posibilidad_80_kg": float(tot_posibilidad_80_kg),
			"posibilidad_50_kg": float(tot_posibilidad_50_kg),
			"posibilidad_80_ton": float(round(tot_posibilidad_80_kg / 1000.0, 3)),
			"posibilidad_50_ton": float(round(tot_posibilidad_50_kg / 1000.0, 3)),
		},
	}


def calcular_sangre_de_grado(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Sangre de grado (Jatropha dioica).
	Sin estadios. Biomasa calculada con fórmulas exponenciales
	de raíz verde y tallo verde. Posibilidad 1%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 1) or 1)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	acumulado = defaultdict(
		lambda: {
			"ind_totales": 0,
			"sitios": set(),
			"raiz_verde": [],
			"peso_total": [],
		}
	)

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue

		acumulado[nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)

		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[nombre_rodal]["sitios"].add(str(sitio).strip())

		cob_ns = _to_float(reg.get("cob_ns", 0.0), 0.0)
		cob_eo = _to_float(reg.get("cob_eo", 0.0), 0.0)
		cob_prom_directo = _to_float(reg.get("cob_prom", 0.0), 0.0)
		if cob_prom_directo > 0:
			cob_prom = cob_prom_directo
		elif cob_ns > 0 and cob_eo > 0:
			cob_prom = (cob_ns + cob_eo) / 2.0
		else:
			cob_prom = 0.0

		raiz_verde_kg = 0.0
		tallo_verde_kg = 0.0
		peso_total_kg = 0.0
		if cob_prom > 0:
			try:
				raiz_verde_kg = math.exp(-7.78649 + (1.822164 * math.log(cob_prom)))
				tallo_verde_kg = math.exp(-10.6114 + (2.237695 * math.log(cob_prom)))
				peso_total_kg = raiz_verde_kg + tallo_verde_kg
			except Exception:
				raiz_verde_kg = 0.0
				tallo_verde_kg = 0.0
				peso_total_kg = 0.0

		acumulado[nombre_rodal]["raiz_verde"].append(float(raiz_verde_kg))
		acumulado[nombre_rodal]["peso_total"].append(float(peso_total_kg))

	rodales_nombres = sorted(set(rodal_superficie.keys()) | set(acumulado.keys()))

	datos_rodal = {"general": {}}
	analisis = {}
	planta_aprovechable = {}
	biomasa = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_biomasa_aprov_kg = 0.0

	for nombre_rodal in rodales_nombres:
		ind_totales = acumulado[nombre_rodal]["ind_totales"]
		n_sitios = len(acumulado[nombre_rodal]["sitios"])
		ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
		ind_prom_redondeado = math.floor(ind_prom_sitio)

		raiz_verde_vals = acumulado[nombre_rodal]["raiz_verde"]
		peso_total_vals = acumulado[nombre_rodal]["peso_total"]
		raiz_verde_prom = (sum(raiz_verde_vals) / len(raiz_verde_vals)) if raiz_verde_vals else 0.0
		peso_total_prom = (sum(peso_total_vals) / len(peso_total_vals)) if peso_total_vals else 0.0
		raiz_verde_redondeado = math.floor(raiz_verde_prom)
		peso_total_redondeado = math.floor(peso_total_prom)

		datos_rodal["general"][nombre_rodal] = {
			"ind_totales": int(ind_totales),
			"ind_prom_sitio": float(ind_prom_sitio),
			"ind_prom_redondeado": int(ind_prom_redondeado),
			"raiz_verde_prom": float(raiz_verde_prom),
			"raiz_verde_redondeado": int(raiz_verde_redondeado),
			"peso_total_prom": float(peso_total_prom),
			"peso_total_redondeado": int(peso_total_redondeado),
		}

		prom_sitio = int(ind_prom_redondeado)
		prom_ha = int(prom_sitio * factor_ha)
		posibilidad_ha = math.floor(prom_ha * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"general": {
				"prom_sitio": int(prom_sitio),
				"prom_ha": int(prom_ha),
				"posibilidad_ha": int(posibilidad_ha),
			}
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_ha = int(prom_ha)
		total_plantas = math.floor(plantas_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		biomasa_aprov_kg = float(posibilidad_plantas * raiz_verde_redondeado)
		biomasa_aprov_ton = float(round(biomasa_aprov_kg / 1000.0, 2))

		biomasa[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"raiz_verde_prom": float(raiz_verde_prom),
			"raiz_verde_redondeado": int(raiz_verde_redondeado),
			"peso_total_prom": float(peso_total_prom),
			"peso_total_redondeado": int(peso_total_redondeado),
			"superficie": float(superficie),
			"biomasa_aprov_kg": float(biomasa_aprov_kg),
			"biomasa_aprov_ton": float(biomasa_aprov_ton),
			"desglose_ton": float(biomasa_aprov_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_biomasa_aprov_kg += biomasa_aprov_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"biomasa": biomasa,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"biomasa_aprov_kg": float(tot_biomasa_aprov_kg),
			"biomasa_aprov_ton": float(round(tot_biomasa_aprov_kg / 1000.0, 2)),
		},
	}


def calcular_sotol(registros: list, rodales: list, factor_ha: int, params: dict):
	"""Sotol (Dasylirion cedrosanum).
	Sin estadios. Biomasa calculada con fórmulas exponenciales
	de piña verde y penca verde. Posibilidad 80%."""
	posibilidad_pct = int(params.get("posibilidad_pct", 80) or 80)

	def _to_float(value, default=0.0):
		try:
			if value in (None, ""):
				return default
			return float(value)
		except (TypeError, ValueError):
			return default

	def _to_int(value, default=0):
		return int(_to_float(value, default))

	rodal_superficie = {}
	for r in rodales:
		nombre = str(r.get("nombre", "")).strip()
		if not nombre:
			continue
		rodal_superficie[nombre] = _to_float(r.get("superficie", 0.0), 0.0)

	acumulado = defaultdict(
		lambda: {
			"ind_totales": 0,
			"sitios": set(),
			"pina_verde": [],
			"penca_verde": [],
			"peso_total": [],
		}
	)

	for reg in registros:
		nombre_rodal = str(reg.get("rodal", "")).strip()
		if not nombre_rodal:
			continue

		acumulado[nombre_rodal]["ind_totales"] += _to_int(reg.get("num_indv", 0), 0)

		sitio = reg.get("sitio", None)
		if sitio not in (None, ""):
			acumulado[nombre_rodal]["sitios"].add(str(sitio).strip())

		cob_ns = _to_float(reg.get("cob_ns", 0.0), 0.0)
		cob_eo = _to_float(reg.get("cob_eo", 0.0), 0.0)
		alt_prom = _to_float(reg.get("alt_prom", 0.0), 0.0)
		cob_prom_directo = _to_float(reg.get("cob_prom", 0.0), 0.0)
		if cob_prom_directo > 0:
			cob_prom = cob_prom_directo
		elif cob_ns > 0 and cob_eo > 0:
			cob_prom = (cob_ns + cob_eo) / 2.0
		else:
			cob_prom = 0.0

		pina_verde_kg = 0.0
		penca_verde_kg = 0.0
		peso_total_kg = 0.0
		if cob_prom > 0 and alt_prom > 0:
			try:
				pina_verde_kg = math.exp(-17.1364 + (1.928293 * math.log(cob_prom * alt_prom)))
				penca_verde_kg = math.exp(-15.5058 + (1.711683 * math.log(cob_prom * alt_prom)))
				peso_total_kg = pina_verde_kg + penca_verde_kg
			except Exception:
				pina_verde_kg = 0.0
				penca_verde_kg = 0.0
				peso_total_kg = 0.0

		acumulado[nombre_rodal]["pina_verde"].append(float(pina_verde_kg))
		acumulado[nombre_rodal]["penca_verde"].append(float(penca_verde_kg))
		acumulado[nombre_rodal]["peso_total"].append(float(peso_total_kg))

	rodales_nombres = sorted(set(rodal_superficie.keys()) | set(acumulado.keys()))

	datos_rodal = {"general": {}}
	analisis = {}
	planta_aprovechable = {}
	biomasa = {}

	tot_superficie = 0.0
	tot_total_plantas = 0
	tot_posibilidad_plantas = 0
	tot_biomasa_aprov_kg = 0.0

	for nombre_rodal in rodales_nombres:
		ind_totales = acumulado[nombre_rodal]["ind_totales"]
		n_sitios = len(acumulado[nombre_rodal]["sitios"])
		ind_prom_sitio = (ind_totales / n_sitios) if n_sitios > 0 else 0.0
		ind_prom_redondeado = math.floor(ind_prom_sitio)

		pina_verde_vals = acumulado[nombre_rodal]["pina_verde"]
		penca_verde_vals = acumulado[nombre_rodal]["penca_verde"]
		peso_total_vals = acumulado[nombre_rodal]["peso_total"]
		pina_verde_prom = (sum(pina_verde_vals) / len(pina_verde_vals)) if pina_verde_vals else 0.0
		penca_verde_prom = (sum(penca_verde_vals) / len(penca_verde_vals)) if penca_verde_vals else 0.0
		peso_total_prom = (sum(peso_total_vals) / len(peso_total_vals)) if peso_total_vals else 0.0
		pina_verde_redondeado = math.floor(pina_verde_prom)
		peso_total_redondeado = math.floor(peso_total_prom)

		datos_rodal["general"][nombre_rodal] = {
			"ind_totales": int(ind_totales),
			"ind_prom_sitio": float(ind_prom_sitio),
			"ind_prom_redondeado": int(ind_prom_redondeado),
			"pina_verde_prom": float(pina_verde_prom),
			"pina_verde_redondeado": int(pina_verde_redondeado),
			"penca_verde_prom": float(penca_verde_prom),
			"peso_total_prom": float(peso_total_prom),
			"peso_total_redondeado": int(peso_total_redondeado),
		}

		prom_sitio = int(ind_prom_redondeado)
		prom_ha = int(prom_sitio * factor_ha)
		posibilidad_ha = math.floor(prom_ha * posibilidad_pct / 100.0)

		analisis[nombre_rodal] = {
			"general": {
				"prom_sitio": int(prom_sitio),
				"prom_ha": int(prom_ha),
				"posibilidad_ha": int(posibilidad_ha),
			}
		}

		superficie = float(rodal_superficie.get(nombre_rodal, 0.0))
		plantas_ha = int(prom_ha)
		total_plantas = math.floor(plantas_ha * superficie)
		posibilidad_plantas = math.floor(total_plantas * posibilidad_pct / 100.0)

		planta_aprovechable[nombre_rodal] = {
			"plantas_ha": int(plantas_ha),
			"superficie": float(superficie),
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
		}

		biomasa_aprov_kg = float(posibilidad_plantas * pina_verde_redondeado)
		biomasa_aprov_ton = float(round(biomasa_aprov_kg / 1000.0, 2))

		biomasa[nombre_rodal] = {
			"total_plantas": int(total_plantas),
			"posibilidad_plantas": int(posibilidad_plantas),
			"pina_verde_prom": float(pina_verde_prom),
			"pina_verde_redondeado": int(pina_verde_redondeado),
			"penca_verde_prom": float(penca_verde_prom),
			"peso_total_prom": float(peso_total_prom),
			"peso_total_redondeado": int(peso_total_redondeado),
			"superficie": float(superficie),
			"biomasa_aprov_kg": float(biomasa_aprov_kg),
			"biomasa_aprov_ton": float(biomasa_aprov_ton),
			"desglose_ton": float(biomasa_aprov_ton),
		}

		tot_superficie += superficie
		tot_total_plantas += total_plantas
		tot_posibilidad_plantas += posibilidad_plantas
		tot_biomasa_aprov_kg += biomasa_aprov_kg

	return {
		"datos_rodal": datos_rodal,
		"analisis": analisis,
		"planta_aprovechable": planta_aprovechable,
		"biomasa": biomasa,
		"totales": {
			"superficie": float(tot_superficie),
			"total_plantas": int(tot_total_plantas),
			"posibilidad_plantas": int(tot_posibilidad_plantas),
			"biomasa_aprov_kg": float(tot_biomasa_aprov_kg),
			"biomasa_aprov_ton": float(round(tot_biomasa_aprov_kg / 1000.0, 2)),
		},
	}
