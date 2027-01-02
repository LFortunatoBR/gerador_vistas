"""
Motor de Integração Física de Ambientes (Zonas Abertas / Conceito Aberto).

Permite unir fisicamente ambientes de escolha do usuário — ou detectar automaticamente
ambientes vizinhos sem parede nem esquadria fechando a divisa — PRESERVANDO os nomes,
áreas e funções individuais de cada ambiente:
  1) Planta de Gesso / RCP (Visor 2D, DXF e PDFs EL-RCP-01, ILU-01, ILU-DET):
     une geometricamente os polígonos de tetos/forros que possuem o mesmo tipo e mesma cota Z,
     eliminando linhas falsas entre ambientes integrados e mantendo linhas cheias onde há variação real de altura;
  2) Simulação Espacial de Iluminância (Lux — ABNT NBR ISO/CIE 8995-1):
     unifica a cavidade de inter-reflexão difusa e permite propagação livre de luz pelas aberturas;
  3) Simulação Espacial de Conforto Térmico & Climatização (°C / BTU/h — ABNT NBR 15220 / 16401):
     consolida carga térmica, ventilação cruzada, capacidade instalada de AC e difusão convectiva 2D
     através dos ambientes fisicamente conectados.
"""

import math
import re
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.ops import unary_union


def _poligono_amb(amb: dict) -> Polygon | None:
    pts = amb.get("poligono") or []
    limpos = [
        (float(p[0]), float(p[1]))
        for p in pts
        if isinstance(p, (list, tuple)) and len(p) >= 2
    ]
    if len(limpos) < 3:
        b = amb.get("bounds")
        if isinstance(b, (list, tuple)) and len(b) >= 4:
            x0, y0, x1, y1 = [float(v) for v in b[:4]]
            limpos = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    if len(limpos) < 3:
        return None
    try:
        poly = Polygon(limpos).buffer(0)
        if poly.is_empty or poly.area < 0.05:
            return None
        if poly.geom_type == "MultiPolygon":
            poly = max(poly.geoms, key=lambda g: g.area)
        return poly
    except Exception:
        return None


def garantir_integracoes_fisicas(dados: dict) -> list[dict]:
    """Garante e normaliza `dados['integracoes_fisicas']` (persistente no Neon e `.bim.json`)."""
    if not isinstance(dados, dict):
        return []
    raw = dados.get("integracoes_fisicas")
    if not isinstance(raw, list):
        raw = []
        dados["integracoes_fisicas"] = raw

    nomes_validos = {str(a.get("nome") or "").strip() for a in (dados.get("ambientes") or []) if isinstance(a, dict)}
    limpa = []
    for idx, g in enumerate(raw, start=1):
        if not isinstance(g, dict):
            continue
        ambs_g = []
        for nm in (g.get("ambientes") or []):
            s = str(nm or "").strip()
            if s and (not nomes_validos or s in nomes_validos) and s not in ambs_g:
                ambs_g.append(s)
        if len(ambs_g) < 2:
            continue
        gid = str(g.get("id") or f"INT{idx:02d}").strip()
        nome_g = str(g.get("nome") or " + ".join(ambs_g[:3])).strip()[:60]
        limpa.append({
            "id": gid,
            "nome": nome_g,
            "ambientes": ambs_g,
            "ativo": bool(g.get("ativo", True)),
            "ignorar_divisoria": bool(g.get("ignorar_divisoria", False)),
        })
    dados["integracoes_fisicas"] = limpa
    return limpa


def _extrair_comprimento_linhas(geom) -> float:
    if geom is None or geom.is_empty:
        return 0.0
    gt = geom.geom_type
    if gt in ("LineString", "LinearRing"):
        return float(geom.length)
    if gt in ("MultiLineString", "GeometryCollection"):
        return sum(_extrair_comprimento_linhas(g) for g in geom.geoms)
    if gt == "Polygon":
        return float(geom.exterior.length) * 0.5
    return 0.0


def detectar_divisas_abertas(
    dados: dict,
    tol_contato_m: float = 0.14,
    tol_barreira_m: float = 0.24,
    min_vao_aberto_m: float = 0.55,
) -> list[dict]:
    """
    Analisa geometricamente todos os pares de ambientes adjacentes e identifica divisas
    que NÃO possuem parede nem esquadria (porta/janela) fechando o vão.

    Retorna lista de dicts: `{"amb1": str, "amb2": str, "extensao_divisa_m": float, "vao_aberto_m": float}`.
    """
    ambs = [a for a in (dados.get("ambientes") or []) if isinstance(a, dict) and a.get("nome")]
    if len(ambs) < 2:
        return []

    polys = []
    for a in ambs:
        p = _poligono_amb(a)
        if p is not None:
            polys.append((str(a["nome"]), p, p.bounds))
    if len(polys) < 2:
        return []

    # Constrói barreira física real = paredes + esquadrias ativas (portas/janelas fecham o ambiente)
    barreiras_geoms = []
    for w in dados.get("paredes") or []:
        try:
            ls = LineString([(float(w["x1"]), float(w["y1"])), (float(w["x2"]), float(w["y2"]))])
            if ls.length >= 0.05:
                barreiras_geoms.append(ls.buffer(tol_barreira_m))
        except Exception:
            pass
    for e in dados.get("esquadrias") or []:
        if not e.get("ativa", True):
            continue
        p1, p2 = e.get("p1_vao"), e.get("p2_vao")
        if p1 and p2:
            try:
                ls = LineString([(float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))])
                if ls.length >= 0.05:
                    barreiras_geoms.append(ls.buffer(tol_barreira_m + 0.06))
            except Exception:
                pass
    uniao_barreiras = unary_union(barreiras_geoms) if barreiras_geoms else None

    pares_abertos: list[dict] = []
    n = len(polys)
    for i in range(n):
        nm1, p1, b1 = polys[i]
        for j in range(i + 1, n):
            nm2, p2, b2 = polys[j]
            # Rejeição rápida por bounding box
            if (
                b1[2] + tol_contato_m * 2.0 < b2[0]
                or b2[2] + tol_contato_m * 2.0 < b1[0]
                or b1[3] + tol_contato_m * 2.0 < b2[1]
                or b2[3] + tol_contato_m * 2.0 < b1[1]
            ):
                continue

            try:
                # Trecho do contorno de p1 que está em contato direto com p2
                divisa = p1.boundary.intersection(p2.buffer(tol_contato_m))
                ext_div = _extrair_comprimento_linhas(divisa)
                if ext_div < min_vao_aberto_m:
                    continue

                if uniao_barreiras is not None:
                    parte_aberta = divisa.difference(uniao_barreiras)
                    vao_aberto = _extrair_comprimento_linhas(parte_aberta)
                else:
                    vao_aberto = ext_div

                # Considera fisicamente conectado se houver vão livre significativo sem parede/esquadria
                if vao_aberto >= min_vao_aberto_m and (vao_aberto >= 0.80 or (vao_aberto / max(1e-4, ext_div)) >= 0.32):
                    pares_abertos.append({
                        "amb1": nm1,
                        "amb2": nm2,
                        "extensao_divisa_m": round(ext_div, 2),
                        "vao_aberto_m": round(vao_aberto, 2),
                    })
            except Exception:
                continue

    return pares_abertos


def resolver_zonas_integradas(
    dados: dict,
    usar_deteccao_auto: bool = True,
) -> dict:
    """
    Combina as integrações manuais (`dados['integracoes_fisicas']`) e, opcionalmente,
    as divisas abertas detectadas automaticamente sem parede/esquadria em componentes conexos.

    Retorna:
      - `zonas`: lista de zonas físicas (`id`, `nome`, `ambientes`, `integrada`, `origem`, `ignorar_divisoria`)
      - `mapa_amb_para_zona`: `{nome_ambiente: zona_dict}`
      - `pares_abertos_auto`: lista de pares abertos detectados geometricamente
    """
    ambs = [a for a in (dados.get("ambientes") or []) if isinstance(a, dict) and a.get("nome")]
    nomes_ord = [str(a["nome"]) for a in ambs]
    if not nomes_ord:
        return {"zonas": [], "mapa_amb_para_zona": {}, "pares_abertos_auto": []}

    manuais = garantir_integracoes_fisicas(dados)
    pares_auto = detectar_divisas_abertas(dados) if usar_deteccao_auto else []

    # Union-Find preservando a ordem dos ambientes
    parent = {nm: nm for nm in nomes_ord}
    origem_edge: dict[str, set[str]] = {nm: set() for nm in nomes_ord}
    nome_manual_hint: dict[str, str] = {}
    ignorar_div_pares: set[tuple[str, str]] = set()

    def _find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: str, b: str, tag: str) -> None:
        if a not in parent or b not in parent:
            return
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[rb] = ra
        origem_edge[a].add(tag)
        origem_edge[b].add(tag)

    # 1) Aplica grupos manuais ativos
    for g in manuais:
        if not g.get("ativo", True):
            continue
        lst = [x for x in g["ambientes"] if x in parent]
        if len(lst) < 2:
            continue
        base_nm = lst[0]
        for outro in lst[1:]:
            _union(base_nm, outro, "manual")
        nome_manual_hint[base_nm] = g["nome"]
        if g.get("ignorar_divisoria", False):
            for ii in range(len(lst)):
                for jj in range(ii + 1, len(lst)):
                    ignorar_div_pares.add((min(lst[ii], lst[jj]), max(lst[ii], lst[jj])))

    # 2) Aplica divisas abertas detectadas automaticamente
    for par in pares_auto:
        _union(par["amb1"], par["amb2"], "auto")

    grupos_comp: dict[str, list[str]] = {}
    for nm in nomes_ord:
        r = _find(nm)
        grupos_comp.setdefault(r, []).append(nm)

    zonas: list[dict] = []
    mapa_amb_para_zona: dict[str, dict] = {}
    z_counter = 1
    for r_key, membros in grupos_comp.items():
        integrada = len(membros) >= 2
        if integrada:
            tags = set()
            hint_m = ""
            for m in membros:
                tags.update(origem_edge.get(m, set()))
                if m in nome_manual_hint and not hint_m:
                    hint_m = nome_manual_hint[m]
            origem = "manual+auto" if ("manual" in tags and "auto" in tags) else ("manual" if "manual" in tags else "auto")
            nome_z = hint_m or (" + ".join(membros[:3]) + (f" (+{len(membros) - 3})" if len(membros) > 3 else ""))
        else:
            origem = "isolado"
            nome_z = membros[0]

        z_obj = {
            "id": f"Z{z_counter:02d}",
            "nome": nome_z,
            "ambientes": membros,
            "integrada": integrada,
            "origem": origem,
        }
        z_counter += 1
        zonas.append(z_obj)
        for m in membros:
            mapa_amb_para_zona[m] = z_obj

    return {
        "zonas": zonas,
        "mapa_amb_para_zona": mapa_amb_para_zona,
        "pares_abertos_auto": pares_auto,
        "ignorar_div_pares": ignorar_div_pares,
    }


def sugerir_integracoes_automaticas(dados: dict) -> tuple[int, str]:
    """Cria grupos explícitos em `dados['integracoes_fisicas']` a partir das divisas abertas detectadas."""
    pares = detectar_divisas_abertas(dados)
    if not pares:
        return 0, "Nenhuma divisa aberta sem parede/esquadria foi detectada automaticamente."

    # Agrupa os pares em componentes conexos
    adj: dict[str, set[str]] = {}
    for p in pares:
        adj.setdefault(p["amb1"], set()).add(p["amb2"])
        adj.setdefault(p["amb2"], set()).add(p["amb1"])

    visit = set()
    comps = []
    for nm in adj:
        if nm in visit:
            continue
        fila = [nm]
        comp = []
        visit.add(nm)
        while fila:
            cur = fila.pop(0)
            comp.append(cur)
            for viz in adj.get(cur, ()):
                if viz not in visit:
                    visit.add(viz)
                    fila.append(viz)
        if len(comp) >= 2:
            comps.append(comp)

    existentes = garantir_integracoes_fisicas(dados)
    sets_exist = [set(g["ambientes"]) for g in existentes]
    adicionados = 0
    for comp in comps:
        sc = set(comp)
        if any(sc == se for se in sets_exist):
            continue
        prox_n = len(existentes) + 1
        nome_sug = " + ".join(comp[:3]) + (f" (+{len(comp) - 3})" if len(comp) > 3 else "")
        existentes.append({
            "id": f"INT{prox_n:02d}",
            "nome": f"Integrado: {nome_sug}"[:56],
            "ambientes": comp,
            "ativo": True,
            "ignorar_divisoria": False,
        })
        sets_exist.append(sc)
        adicionados += 1

    if adicionados == 0:
        return 0, "Todas as divisas abertas detectadas já estavam cadastradas como integrações."
    return adicionados, f"✨ {adicionados} zona(s) fisicamente integrada(s) detectada(s) e salva(s)!"


def unir_poligonos_teto_por_integracao(
    tetos_itens: list[dict],
    dados: dict,
    usar_deteccao_auto: bool = True,
    tol_z_m: float = 0.02,
) -> tuple[list[dict], list[dict]]:
    """
    Une geometricamente os polígonos de teto/forro/laje de ambientes que pertençam à MESMA
    zona fisicamente integrada E possuam o MESMO tipo de teto e MESMA cota Z (`|Δz| <= tol_z_m`).

    - Remove a linha falsa entre ambientes integrados com o mesmo teto (ex.: Sala Estar + Sala Jantar + Cozinha + Circulação em Forro +2.70m);
    - Mantém a linha cheia de transição onde houver diferença real de altura ou tipo de teto;
    - Preserva `rotulos_ambientes` com o nome e a cota individual de cada ambiente.

    Retorna `(contornos_teto_unidos, rotulos_ambientes)`.
    """
    if not tetos_itens:
        return [], []

    res_z = resolver_zonas_integradas(dados, usar_deteccao_auto=usar_deteccao_auto)
    mapa_z = res_z["mapa_amb_para_zona"]

    # Agrupa por (zona_id, tipo_teto, z_teto_arredondado_2cm)
    grupos: dict[tuple, list[dict]] = {}
    ordem_chaves: list[tuple] = []
    for it in tetos_itens:
        nm = str(it.get("nome") or "")
        z_obj = mapa_z.get(nm)
        zid = z_obj["id"] if (z_obj and z_obj.get("integrada")) else f"SOLO:{nm}"
        z_bin = round(float(it.get("z_teto", 2.70)) / max(0.01, tol_z_m))
        chave = (zid, str(it.get("tipo_teto") or "forro"), z_bin)
        if chave not in grupos:
            grupos[chave] = []
            ordem_chaves.append(chave)
        grupos[chave].append(it)

    contornos_out: list[dict] = []
    for ch in ordem_chaves:
        itens_g = grupos[ch]
        ref = itens_g[0]
        if len(itens_g) == 1:
            poly_pts = ref.get("poligono") or []
            contornos_out.append({
                "nome": ref.get("nome", ""),
                "nomes": [ref.get("nome", "")],
                "cx": float(ref.get("cx", 0.0)),
                "cy": float(ref.get("cy", 0.0)),
                "poligono": poly_pts,
                "furos": [],
                "z_teto": float(ref.get("z_teto", 2.70)),
                "tipo_teto": ref.get("tipo_teto", "forro"),
                "tier": ref.get("tier", "medio"),
                "rotulo_z": ref.get("rotulo_z", ""),
                "integrado": False,
            })
            continue

        # União morfológica limpa (+3 cm -> unary_union -> -3 cm) elimina frestas numéricas entre polígonos vizinhos
        sh_polys = []
        for it in itens_g:
            pts = it.get("poligono") or []
            if len(pts) >= 3:
                try:
                    p = Polygon([(float(q[0]), float(q[1])) for q in pts]).buffer(0)
                    if not p.is_empty and p.area > 0.05:
                        sh_polys.append(p.buffer(0.03, join_style=2))
                except Exception:
                    pass

        if not sh_polys:
            for it in itens_g:
                contornos_out.append({**it, "nomes": [it.get("nome", "")], "furos": [], "integrado": False})
            continue

        try:
            unido = unary_union(sh_polys).buffer(-0.03, join_style=2)
            if unido.is_empty:
                unido = unary_union([Polygon([(float(q[0]), float(q[1])) for q in it.get("poligono") or []]).buffer(0) for it in itens_g if len(it.get("poligono") or []) >= 3])
            partes = [unido] if unido.geom_type == "Polygon" else [g for g in getattr(unido, "geoms", []) if g.geom_type == "Polygon" and g.area > 0.05]
        except Exception:
            partes = []

        if not partes:
            for it in itens_g:
                contornos_out.append({**it, "nomes": [it.get("nome", "")], "furos": [], "integrado": False})
            continue

        nomes_g = [str(it.get("nome") or "") for it in itens_g]
        for poly_p in partes:
            ext_ring = [[round(float(x), 4), round(float(y), 4)] for x, y in poly_p.exterior.coords]
            furos_rings = [
                [[round(float(x), 4), round(float(y), 4)] for x, y in hole.coords]
                for hole in poly_p.interiors
                if len(hole.coords) >= 4
            ]
            c_pt = poly_p.representative_point()
            contornos_out.append({
                "nome": " + ".join(nomes_g),
                "nomes": nomes_g,
                "cx": round(float(c_pt.x), 4),
                "cy": round(float(c_pt.y), 4),
                "poligono": ext_ring,
                "furos": furos_rings,
                "z_teto": float(ref.get("z_teto", 2.70)),
                "tipo_teto": ref.get("tipo_teto", "forro"),
                "tier": ref.get("tier", "medio"),
                "rotulo_z": ref.get("rotulo_z", ""),
                "integrado": True,
            })

    # Mantém ordenação do teto mais alto para o mais baixo (linha cheia forte sempre por cima nos degraus)
    contornos_out.sort(key=lambda x: -float(x.get("z_teto", 2.70)))

    rotulos_ambs = [
        {
            "nome": str(it.get("nome") or ""),
            "cx": round(float(it.get("cx", 0.0)), 4),
            "cy": round(float(it.get("cy", 0.0)), 4),
            "z_teto": float(it.get("z_teto", 2.70)),
            "tipo_teto": str(it.get("tipo_teto") or "forro"),
            "tier": str(it.get("tier") or "medio"),
            "rotulo_z": str(it.get("rotulo_z") or ""),
        }
        for it in tetos_itens
    ]
    return contornos_out, rotulos_ambs


def renderizar_ui_integracao_ambientes(
    st_mod,
    dados: dict,
    cfg: dict,
    prefixo_key: str = "int_amb",
    limpar_cache_fn=None,
) -> None:
    """
    Componente de interface reutilizável para unir fisicamente ambientes de escolha do usuário
    (sem fundir/perder os nomes e funções individuais) e ativar a detecção automática de divisas abertas.
    """
    bio = cfg.setdefault("bioclimatico", {})
    bio.setdefault("integrar_abertos_auto", True)
    grupos = garantir_integracoes_fisicas(dados)
    nomes_ambs = [str(a["nome"]) for a in (dados.get("ambientes") or []) if isinstance(a, dict) and a.get("nome")]

    c_top1, c_top2 = st_mod.columns([1.6, 1.0])
    bio["integrar_abertos_auto"] = c_top1.checkbox(
        "✨ Detectar automaticamente ambientes sem parede/esquadria divisória (RCP + Lux + Clima)",
        value=bool(bio.get("integrar_abertos_auto", True)),
        key=f"{prefixo_key}_chk_auto",
        help="Sempre que dois ambientes vizinhos não tiverem parede nem porta/janela fechando a divisa, o sistema os trata como um único espaço físico contínuo sem apagar seus nomes.",
    )
    if c_top2.button("🔎 Salvar Divisas Abertas como Grupos", use_container_width=True, key=f"{prefixo_key}_btn_auto_save"):
        n_add, msg_a = sugerir_integracoes_automaticas(dados)
        if callable(limpar_cache_fn):
            limpar_cache_fn()
        st_mod.toast(msg_a, icon="🔗")
        if n_add > 0:
            st_mod.rerun()

    res_z = resolver_zonas_integradas(dados, usar_deteccao_auto=bool(bio.get("integrar_abertos_auto", True)))
    zonas_int = [z for z in res_z["zonas"] if z["integrada"]]
    if zonas_int:
        resumo_z = "  •  ".join(f"**{z['nome']}** ({' + '.join(z['ambientes'])})" for z in zonas_int)
        st_mod.info(f"🔗 **Zonas fisicamente integradas ativas ({len(zonas_int)}):** {resumo_z}")
    else:
        st_mod.caption("Nenhuma zona integrada ativa no momento. Selecione 2 ou mais ambientes abaixo para uni-los fisicamente.")

    c_add1, c_add2, c_add3 = st_mod.columns([1.7, 1.1, 0.9])
    sel_novo = c_add1.multiselect(
        "Escolher ambientes fisicamente conectados:",
        options=nomes_ambs,
        key=f"{prefixo_key}_ms_novo",
        placeholder="Ex.: Sala Estar, Sala Jantar, Cozinha, Circulação",
    )
    sug_nm = " + ".join(sel_novo[:3])[:44] if len(sel_novo) >= 2 else "Área Social Integrada"
    nome_novo = c_add2.text_input("Nome da Zona Integrada:", value=sug_nm, key=f"{prefixo_key}_txt_nome")
    ign_div = c_add3.checkbox(
        "Ignorar mureta/balcão na divisa",
        value=False,
        key=f"{prefixo_key}_chk_igndiv",
        help="Marque se houver uma mureta/balcão desenhado na layer de paredes entre esses ambientes que não bloqueia ar nem luz.",
    )
    if st_mod.button(
        "➕ Criar / Salvar Integração Física (Mantendo Nomes Individuais)",
        type="primary",
        use_container_width=True,
        disabled=len(sel_novo) < 2,
        key=f"{prefixo_key}_btn_add",
    ):
        prox_id = f"INT{len(grupos) + 1:02d}"
        grupos.append({
            "id": prox_id,
            "nome": nome_novo.strip() or sug_nm,
            "ambientes": list(sel_novo),
            "ativo": True,
            "ignorar_divisoria": bool(ign_div),
        })
        if callable(limpar_cache_fn):
            limpar_cache_fn()
        st_mod.toast(f"🔗 Zona integrada '{nome_novo}' criada ({len(sel_novo)} ambientes)!", icon="🔗")
        st_mod.rerun()

    if grupos:
        st_mod.markdown("**Integrações manuais salvas no projeto:**")
        for idx_g, g in enumerate(list(grupos)):
            cg1, cg2, cg3, cg4 = st_mod.columns([0.45, 2.3, 0.9, 0.5])
            g["ativo"] = cg1.checkbox("Ativo", value=bool(g.get("ativo", True)), key=f"{prefixo_key}_at_{idx_g}_{g['id']}", label_visibility="collapsed")
            cg2.markdown(f"**{g['nome']}** — `{' + '.join(g['ambientes'])}`")
            g["ignorar_divisoria"] = cg3.checkbox("Sem barreira", value=bool(g.get("ignorar_divisoria", False)), key=f"{prefixo_key}_idv_{idx_g}_{g['id']}")
            if cg4.button("🗑️", key=f"{prefixo_key}_del_{idx_g}_{g['id']}", use_container_width=True):
                grupos.pop(idx_g)
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st_mod.rerun()
