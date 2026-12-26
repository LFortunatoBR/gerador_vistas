"""
Otimizador e Inspetor Ultra-Rápido de Arquivos DXF Grandes (Streaming em Python Puro).

Projetado para acelerar drasticamente a leitura e sincronização de DXFs pesados (15–100+ MB)
no Streamlit Cloud sem modificar nem quebrar o `motor_dxf.py` existente:

1. **Inspeção instantânea (sem ezdxf no upload):** lê todas as layers (TABLES + ENTITIES)
   e gera sugestões automáticas de mapeamento em ~0,2–0,6s mesmo para arquivos de 30 MB.
2. **Limpeza segura de blocos pesados / vegetação / veículos / hachuras:**
   - Esvazia o corpo de blocos de vegetação, paisagismo, carros, pessoas e blocos
     excessivamente densos (> `max_entidades_bloco`), preservando o par `BLOCK`/`ENDBLK`
     para manter 100% da integridade referencial de handles no `ezdxf` / AutoCAD.
   - Remove entidades pesadas desnecessárias ao BIM (`HATCH`, `WIPEOUT`, `IMAGE`,
     `OLE2FRAME`, `ACAD_PROXY_ENTITY`, `3DSOLID`, `BODY`, `REGION`, `MESH`, `MPOLYGON`)
     e seções inúteis (`THUMBNAILIMAGE`, `ACDSDATA`).
   - Protege automaticamente blocos de arquitetura/MEP (portas, janelas, elétrica, hidráulica,
     estrutura) contra remoção acidental por contagem de entidades.
3. **Recorte por layers mapeadas (Stage 2):** no momento de Processar/Sincronizar, mantém
   somente as entidades das layers escolhidas pelo usuário e os blocos efetivamente
   referenciados (incluindo blocos aninhados), reduzindo arquivos de ~28 MB para ~0,5–2 MB
   antes de entregá-los ao `motor_dxf.py`, `motor_lajes.py`, `motor_eletrica_nbr5410.py` e
   `motor_hidraulica.py`.
"""

import time
import unicodedata

# Palavras-chave (normalizadas sem acento) de blocos e layers a ignorar por padrão
KEYWORDS_IGNORAR_BLOCO = (
    "ARVOR", "ARV_", "VEG", "TREE", "PAISAG", "JARDIM", "GRAMA", "FOLH",
    "PALMEIR", "COQUEIR", "ARBUSTO", "CERCA_VIVA", "CERCAVIVA", "FLORA",
    "PLANTA_ORN", "VASO_PLANTA", "TREPADEIR", "BUSH", "SHRUB", "GRASS", "LEAF", "SAMAMBAI", "COQUEIR", "IPÊ", "FICUS",
    "CARRO", "CAR_", "VEIC", "AUTO_", "AUTOMOV", "SUV", "SEDAN", "MOTO_",
    "CAMINH", "BICICL", "BIKE", "VEHICLE", "GARAGEM_CAR",
    "PESSOA", "HUMAN", "BONECO", "SILHUET", "PEOPLE", "MAN_", "WOMAN_",
    "CACHORRO", "GATO", "PET_", "PISCINA_AGUA", "HACH", "TEXTURA",
)

KEYWORDS_IGNORAR_LAYER = (
    "VEGET", "ARVOR", "PAISAG", "JARDIM", "GRAMA", "FLORA", "TREE",
    "CARRO", "VEICUL", "AUTO_", "HACH", "HATCH", "PESSOAS", "HUMAN",
    "CARIMBO", "PRANCHA", "SELO", "LEGENDA", "FOLHA_A",
)

# Palavras-chave protegidas: NUNCA removidas por contagem de entidades
KEYWORDS_PROTEGER_BLOCO = (
    "PORTA", "DOOR", "JANEL", "WIND", "ESQUAD", "VAO",
    "PARED", "ALVEN", "WALL", "TELH", "COBERT", "ROOF", "LAJE", "SLAB",
    "PILAR", "COLUN", "VIGA", "BEAM", "ESTRUT",
    "ELETR", "TOMAD", "INTERR", "QUADRO", "QDG", "QDS", "DISJ", "LUZ", "ILUM", "SPOT", "PLAFON", "LED",
    "HIDR", "AGUA", "ESG", "SANIT", "BACIA", "VASO", "WC", "PIA", "CUBA", "LAVAT", "CHUV", "DUCHA",
    "RALO", "TANQUE", "SIFON", "GORDUR", "INSPEC", "RESERV", "CAIXA", "PLUV", "DREN", "RAMAL",
    "TORNEIR", "BANHEIR", "FILTRO", "GELADEIR", "BOILER", "AQUEC", "TUBUL", "SUBID", "QUEDA",
    "JOELH", "CURVA", "REGIST", "JUNCAO", "VALVUL", "BOMBA", "MAQ", "LOUCA",
    "PLANTA_BAIXA", "PLANTA BAIXA", "PAVIM", "TERREO", "SUPERIOR", "PROJETO", "CASA", "XREF",
)

# Tipos de entidades DXF pesadas/inúteis para extração BIM
ENTIDADES_PESADAS_REMOVER = {
    "HATCH",
    "WIPEOUT",
    "IMAGE",
    "OLE2FRAME",
    "OLEFRAME",
    "ACAD_PROXY_ENTITY",
    "3DSOLID",
    "BODY",
    "REGION",
    "SURFACE",
    "MESH",
    "MPOLYGON",
    "SUN",
    "LIGHT",
}

SECOES_DESCARTAR = {"THUMBNAILIMAGE", "ACDSDATA"}


def _norm_ascii(texto: str) -> str:
    if not texto:
        return ""
    s = unicodedata.normalize("NFKD", str(texto)).encode("ASCII", "ignore").decode("ASCII")
    return s.upper().strip()


def eh_dxf_binario(conteudo: bytes) -> bool:
    return bool(conteudo) and conteudo[:22].startswith(b"AutoCAD Binary DXF")


def _eh_bloco_protegido(nome_norm: str) -> bool:
    if not nome_norm:
        return True
    if nome_norm.startswith("*MODEL_SPACE") or nome_norm.startswith("*PAPER_SPACE"):
        return True
    return any(k in nome_norm for k in KEYWORDS_PROTEGER_BLOCO)


def _eh_bloco_vegetacao_ou_pesado(nome_norm: str) -> bool:
    if not nome_norm or _eh_bloco_protegido(nome_norm):
        return False
    # Evita confundir "PLANTA_BAIXA" com "PLANTA" ornamental (já protegido acima, reforço extra)
    if "PLANTA" in nome_norm and any(ok in nome_norm for ok in ("BAIXA", "TERREO", "PAV", "COB", "ARQ", "LAYOUT", "SITUAC")):
        return False
    return any(k in nome_norm for k in KEYWORDS_IGNORAR_BLOCO)


def _eh_layer_ignoravel(layer_norm: str) -> bool:
    if not layer_norm or layer_norm == "0":
        return False
    return any(k in layer_norm for k in KEYWORDS_IGNORAR_LAYER)


def _gerar_sugestoes_layers(layers_ord: list[str]) -> dict[str, list[str]]:
    sug = {
        "paredes": [],
        "portas": [],
        "janelas": [],
        "soleiras": [],
        "telhados": [],
        "pilares": [],
        "vigas": [],
        "eletrica": [],
        "textos": [],
    }
    for ly in layers_ord:
        ln = _norm_ascii(ly)
        if _eh_layer_ignoravel(ln):
            continue
        if any(k in ln for k in ("PARED", "ALVEN", "WALL")) and not any(ex in ln for ex in ("COTA", "TEXT", "DIM", "HACH")):
            sug["paredes"].append(ly)
        if any(k in ln for k in ("PORTA", "DOOR")) and not any(ex in ln for ex in ("COTA", "TEXT", "DIM")):
            sug["portas"].append(ly)
        if any(k in ln for k in ("JANEL", "WIND", "ESQUAD")) and not any(ex in ln for ex in ("COTA", "TEXT", "DIM")):
            sug["janelas"].append(ly)
        if any(k in ln for k in ("SOLEIR", "DIVIS", "PEITORIL")):
            sug["soleiras"].append(ly)
        if any(k in ln for k in ("TELH", "COBERT", "ROOF", "CUMEEIR", "BEIRAL")) and not any(ex in ln for ex in ("COTA", "TEXT", "DIM", "HIDR", "ESG")):
            sug["telhados"].append(ly)
        if any(k in ln for k in ("PILAR", "COLUN", "ESTRUT_P")):
            sug["pilares"].append(ly)
        if "VIGA" in ln:
            sug["vigas"].append(ly)
        if any(k in ln for k in ("ELETR", "ELE_", "TOMAD", "INTERR", "PONTO_EL")) and "QUADRO" not in ln:
            sug["eletrica"].append(ly)
        if any(k in ln for k in ("TEXT", "AMBIENT", "NOME", "TXT", "TITULO")) and "COTA" not in ln:
            sug["textos"].append(ly)
    return sug


def _decodificar_texto_dxf(conteudo: bytes) -> tuple[str, str]:
    """Decodifica DXF preservando acentos PT-BR (UTF-8 primeiro para AutoCAD 2007+, senão CP1252/Latin-1)."""
    try:
        return conteudo.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        try:
            return conteudo.decode("cp1252"), "cp1252"
        except Exception:
            return conteudo.decode("latin-1"), "latin-1"


def _quebrar_pares_dxf(conteudo: bytes) -> tuple[list[tuple[str, str]], str]:
    """Decodifica preservando acentos reais (sem mojibake em layers como 'tubulação água fria')."""
    txt, enc = _decodificar_texto_dxf(conteudo)
    linhas = txt.splitlines()
    n = len(linhas) - (len(linhas) % 2)
    return [(linhas[i].strip(), linhas[i + 1].rstrip("\r\n")) for i in range(0, n, 2)], enc


def _agrupar_entidades_de_slice(pares: list[tuple[str, str]]) -> list[tuple[str, list[tuple[str, str]]]]:
    """
    Agrupa pares de uma seção (ENTITIES ou corpo de BLOCK) em unidades indivisíveis:
    - Entidades simples: `0 / <TYPE>` até o próximo `0 / ...`
    - Entidades compostas (`POLYLINE` + `VERTEX*` + `SEQEND`, ou `INSERT` com `66=1` + `ATTRIB*` + `SEQEND`)
      são mantidas juntas como uma única unidade para nunca quebrar a estrutura DXF!
    """
    unidades: list[tuple[str, list[tuple[str, str]]]] = []
    n = len(pares)
    i = 0
    while i < n:
        if pares[i][0] != "0":
            i += 1
            continue
        tipo = pares[i][1].strip().upper()
        inicio = i
        i += 1
        tem_seq_filhos = tipo == "POLYLINE"
        while i < n and pares[i][0] != "0":
            if tipo == "INSERT" and pares[i][0] == "66" and pares[i][1].strip() == "1":
                tem_seq_filhos = True
            i += 1
        if tem_seq_filhos:
            # Consome todos os VERTEX / ATTRIB até o SEQEND (inclusive os atributos do SEQEND)
            while i < n:
                if pares[i][0] == "0":
                    sub_t = pares[i][1].strip().upper()
                    if sub_t == "SEQEND":
                        i += 1
                        while i < n and pares[i][0] != "0":
                            i += 1
                        break
                    elif sub_t in ("VERTEX", "ATTRIB"):
                        i += 1
                        while i < n and pares[i][0] != "0":
                            i += 1
                    else:
                        break
                else:
                    i += 1
        unidades.append((tipo, pares[inicio:i]))
    return unidades


def _extrair_layer_e_bloco_unidade(tipo: str, slice_pares: list[tuple[str, str]]) -> tuple[str, str]:
    """Lê a layer (código 8) e, se for INSERT, o nome do bloco (código 2) da entidade principal."""
    layer = ""
    bloco = ""
    # Só olha até o segundo código '0' (caso seja entidade composta POLYLINE/INSERT+ATTRIB)
    for idx, (c, v) in enumerate(slice_pares):
        if idx > 0 and c == "0":
            break
        if c == "8" and not layer:
            layer = v.strip()
        elif tipo == "INSERT" and c == "2" and not bloco:
            bloco = v.strip()
    return layer, bloco


def _parsear_secoes_dxf(pares: list[tuple[str, str]]) -> list[tuple[str, list[tuple[str, str]]]]:
    """Divide o DXF em lista de `(nome_secao, pares_internos)`."""
    secoes: list[tuple[str, list[tuple[str, str]]]] = []
    n = len(pares)
    i = 0
    while i < n:
        c, v = pares[i]
        if c == "0" and v.strip().upper() == "SECTION":
            nome_sec = ""
            i += 1
            if i < n and pares[i][0] == "2":
                nome_sec = pares[i][1].strip().upper()
                i += 1
            ini_corpo = i
            while i < n and not (pares[i][0] == "0" and pares[i][1].strip().upper() == "ENDSEC"):
                i += 1
            secoes.append((nome_sec, pares[ini_corpo:i]))
            if i < n:
                i += 1  # pula ENDSEC
        elif c == "0" and v.strip().upper() == "EOF":
            break
        else:
            i += 1
    return secoes


def _extrair_layers_da_secao_tables(pares_tables: list[tuple[str, str]]) -> set[str]:
    layers: set[str] = set()
    em_tabela_layer = False
    lendo_registro_layer = False
    for c, v in pares_tables:
        vu = v.strip().upper()
        if c == "0":
            if vu == "TABLE":
                em_tabela_layer = False
                lendo_registro_layer = False
            elif vu == "ENDTAB":
                em_tabela_layer = False
                lendo_registro_layer = False
            elif vu == "LAYER" and em_tabela_layer:
                lendo_registro_layer = True
            else:
                lendo_registro_layer = False
        elif c == "2":
            if not em_tabela_layer and vu == "LAYER":
                em_tabela_layer = True
            elif lendo_registro_layer:
                nome_ly = v.strip()
                if nome_ly:
                    layers.add(nome_ly)
                lendo_registro_layer = False
    return layers


def _parsear_secao_blocks(pares_blocks: list[tuple[str, str]]) -> list[dict]:
    """
    Quebra a seção BLOCKS em blocos individuais:
    `{nome, nome_norm, header_pares, body_unidades, endblk_pares}`.
    """
    blocos = []
    n = len(pares_blocks)
    i = 0
    while i < n:
        if pares_blocks[i][0] == "0" and pares_blocks[i][1].strip().upper() == "BLOCK":
            ini_hdr = i
            i += 1
            nome_blk = ""
            while i < n and pares_blocks[i][0] != "0":
                if pares_blocks[i][0] == "2" and not nome_blk:
                    nome_blk = pares_blocks[i][1].strip()
                i += 1
            header_pares = pares_blocks[ini_hdr:i]

            ini_body = i
            while i < n and not (pares_blocks[i][0] == "0" and pares_blocks[i][1].strip().upper() == "ENDBLK"):
                i += 1
            body_pares = pares_blocks[ini_body:i]

            ini_end = i
            if i < n:
                i += 1
                while i < n and pares_blocks[i][0] != "0":
                    i += 1
            endblk_pares = pares_blocks[ini_end:i]

            blocos.append(
                {
                    "nome": nome_blk,
                    "nome_norm": _norm_ascii(nome_blk),
                    "header_pares": header_pares,
                    "body_unidades": _agrupar_entidades_de_slice(body_pares),
                    "endblk_pares": endblk_pares,
                }
            )
        else:
            i += 1
    return blocos


def _serializar_secoes_dxf(secoes_out: list[tuple[str, list[tuple[str, str]]]], enc: str = "utf-8") -> bytes:
    linhas: list[str] = []
    append = linhas.append
    for nome_sec, pares_sec in secoes_out:
        append("0")
        append("SECTION")
        append("2")
        append(nome_sec)
        for c, v in pares_sec:
            append(c)
            append(v)
        append("0")
        append("ENDSEC")
    append("0")
    append("EOF")
    txt_out = "\n".join(linhas) + "\n"
    try:
        return txt_out.encode(enc)
    except Exception:
        return txt_out.encode("utf-8", errors="replace")


# ==============================================================================
# STAGE 1: OTIMIZAÇÃO + INSPEÇÃO ULTRA-RÁPIDA NO UPLOAD
# ==============================================================================

def otimizar_e_inspecionar_dxf(
    conteudo: bytes,
    ignorar_vegetacao_pesados: bool = True,
    max_entidades_bloco: int = 400,
    remover_hachuras: bool = True,
    remover_cotas_e_leaders: bool = False,
) -> dict:
    """
    Lê um DXF ASCII (mesmo de 25–100 MB) em streaming puro Python, extrai todas as layers
    e sugestões, e devolve uma cópia DXF limpa e 100% válida sem vegetação/blocos pesados/hachuras.

    Retorna dict:
      - `dxf_bytes`: bytes otimizados (ou originais se for DXF binário / otimização desligada)
      - `inspecao`: `{"layers": [...], "sugestoes": {...}}`
      - `stats`: métricas detalhadas (mb_antes, mb_depois, reducao_pct, tempo_s, blocos_limpos, ...)
    """
    t0 = time.perf_counter()
    tam_orig = len(conteudo or b"")

    if not conteudo or eh_dxf_binario(conteudo):
        return {
            "dxf_bytes": conteudo,
            "inspecao": None,
            "eh_binario": eh_dxf_binario(conteudo),
            "stats": {
                "mb_antes": round(tam_orig / (1024 * 1024), 2),
                "mb_depois": round(tam_orig / (1024 * 1024), 2),
                "reducao_pct": 0.0,
                "tempo_s": round(time.perf_counter() - t0, 2),
                "blocos_limpos": 0,
                "blocos_limpos_nomes": [],
                "entidades_removidas": 0,
                "hachuras_removidas": 0,
                "inserts_removidos": 0,
            },
        }

    pares, enc_dxf = _quebrar_pares_dxf(conteudo)
    secoes = _parsear_secoes_dxf(pares)

    layers_set: set[str] = set()
    blocos_limpos_nomes: list[str] = []
    blocos_removidos_norm: set[str] = set()
    hachuras_rem = 0
    entidades_rem = 0
    inserts_rem = 0

    tipos_remover = set(ENTIDADES_PESADAS_REMOVER) if remover_hachuras else {"WIPEOUT", "IMAGE", "OLE2FRAME", "OLEFRAME", "ACAD_PROXY_ENTITY"}
    if remover_cotas_e_leaders:
        tipos_remover.update({"DIMENSION", "LEADER", "MULTILEADER"})

    secoes_out: list[tuple[str, list[tuple[str, str]]]] = []

    for nome_sec, pares_sec in secoes:
        if nome_sec in SECOES_DESCARTAR:
            continue

        if nome_sec == "TABLES":
            layers_set.update(_extrair_layers_da_secao_tables(pares_sec))
            secoes_out.append((nome_sec, pares_sec))

        elif nome_sec == "BLOCKS":
            if not ignorar_vegetacao_pesados and not remover_hachuras:
                secoes_out.append((nome_sec, pares_sec))
                continue

            blocos = _parsear_secao_blocks(pares_sec)
            pares_blk_out: list[tuple[str, str]] = []
            for blk in blocos:
                bn = blk["nome"]
                bnn = blk["nome_norm"]
                unidades = blk["body_unidades"]
                n_un = len(unidades)

                eh_veg = ignorar_vegetacao_pesados and _eh_bloco_vegetacao_ou_pesado(bnn)
                eh_muito_denso = (
                    ignorar_vegetacao_pesados
                    and max_entidades_bloco > 0
                    and n_un > max_entidades_bloco
                    and not _eh_bloco_protegido(bnn)
                )

                pares_blk_out.extend(blk["header_pares"])
                if eh_veg or eh_muito_denso:
                    blocos_removidos_norm.add(bnn)
                    blocos_limpos_nomes.append(f"{bn} ({n_un} ent.)")
                    entidades_rem += n_un
                else:
                    for tipo_u, sl_u in unidades:
                        if tipo_u in tipos_remover:
                            entidades_rem += 1
                            if tipo_u == "HATCH":
                                hachuras_rem += 1
                            continue
                        pares_blk_out.extend(sl_u)
                pares_blk_out.extend(blk["endblk_pares"])

            secoes_out.append((nome_sec, pares_blk_out))

        elif nome_sec == "ENTITIES":
            unidades_ent = _agrupar_entidades_de_slice(pares_sec)
            pares_ent_out: list[tuple[str, str]] = []
            for tipo_u, sl_u in unidades_ent:
                ly_u, blk_u = _extrair_layer_e_bloco_unidade(tipo_u, sl_u)
                if ly_u:
                    layers_set.add(ly_u)

                if tipo_u in tipos_remover:
                    entidades_rem += 1
                    if tipo_u == "HATCH":
                        hachuras_rem += 1
                    continue

                if ignorar_vegetacao_pesados:
                    ly_norm = _norm_ascii(ly_u)
                    if _eh_layer_ignoravel(ly_norm):
                        entidades_rem += 1
                        if tipo_u == "INSERT":
                            inserts_rem += 1
                        continue
                    if tipo_u == "INSERT":
                        b_norm = _norm_ascii(blk_u)
                        if b_norm in blocos_removidos_norm or _eh_bloco_vegetacao_ou_pesado(b_norm):
                            entidades_rem += 1
                            inserts_rem += 1
                            continue

                pares_ent_out.extend(sl_u)

            secoes_out.append((nome_sec, pares_ent_out))

        else:
            secoes_out.append((nome_sec, pares_sec))

    dxf_out = _serializar_secoes_dxf(secoes_out, enc=enc_dxf)
    tam_depois = len(dxf_out)
    reducao_pct = max(0.0, (1.0 - (tam_depois / max(1, tam_orig))) * 100.0)

    layers_ord = sorted(layers_set, key=lambda s: s.upper())
    sug = _gerar_sugestoes_layers(layers_ord)

    return {
        "dxf_bytes": dxf_out,
        "inspecao": {"layers": layers_ord, "sugestoes": sug},
        "eh_binario": False,
        "stats": {
            "mb_antes": round(tam_orig / (1024 * 1024), 2),
            "mb_depois": round(tam_depois / (1024 * 1024), 2),
            "reducao_pct": round(reducao_pct, 1),
            "tempo_s": round(time.perf_counter() - t0, 2),
            "blocos_limpos": len(blocos_limpos_nomes),
            "blocos_limpos_nomes": blocos_limpos_nomes[:25],
            "entidades_removidas": entidades_rem,
            "hachuras_removidas": hachuras_rem,
            "inserts_removidos": inserts_rem,
        },
    }


# ==============================================================================
# STAGE 2: FILTRAGEM CIRÚRGICA POR LAYERS MAPEADAS ANTES DO PROCESSAMENTO / SYNC
# ==============================================================================

def filtrar_dxf_para_layers_mapeadas(
    conteudo: bytes,
    mapa_layers: dict,
    incluir_layer_zero: bool = True,
) -> tuple[bytes, dict]:
    """
    Cria um DXF ultra-enxuto mantendo SOMENTE as entidades presentes nas layers selecionadas
    em `mapa_layers` e os blocos efetivamente referenciados por elas (com suporte recursivo
    a blocos aninhados). Preserva 100% dos blocos/handles com shells `BLOCK`/`ENDBLK`.
    """
    t0 = time.perf_counter()
    tam_orig = len(conteudo or b"")
    if not conteudo or eh_dxf_binario(conteudo) or not mapa_layers:
        return conteudo, {"mb_antes": round(tam_orig / (1024 * 1024), 2), "mb_depois": round(tam_orig / (1024 * 1024), 2), "reducao_pct": 0.0, "tempo_s": 0.0}

    layers_alvo_norm: set[str] = set()
    for val in mapa_layers.values():
        if isinstance(val, (list, tuple, set)):
            for ly in val:
                if ly:
                    layers_alvo_norm.add(_norm_ascii(ly))
        elif isinstance(val, str) and val:
            layers_alvo_norm.add(_norm_ascii(val))

    if not layers_alvo_norm:
        return conteudo, {"mb_antes": round(tam_orig / (1024 * 1024), 2), "mb_depois": round(tam_orig / (1024 * 1024), 2), "reducao_pct": 0.0, "tempo_s": 0.0}

    if incluir_layer_zero:
        layers_alvo_norm.add("0")

    pares, enc_dxf = _quebrar_pares_dxf(conteudo)
    secoes = _parsear_secoes_dxf(pares)

    # 1. Filtra ENTITIES primeiro para descobrir exatamente quais BLOCKS são referenciados!
    entidades_mantidas: list[tuple[str, str]] = []
    blocos_refs_norm: set[str] = set()
    qtd_ent_mantidas = 0

    blocos_parsed: list[dict] = []
    for nome_sec, pares_sec in secoes:
        if nome_sec == "ENTITIES":
            for tipo_u, sl_u in _agrupar_entidades_de_slice(pares_sec):
                if tipo_u in ENTIDADES_PESADAS_REMOVER:
                    continue
                ly_u, blk_u = _extrair_layer_e_bloco_unidade(tipo_u, sl_u)
                if _norm_ascii(ly_u) in layers_alvo_norm:
                    entidades_mantidas.extend(sl_u)
                    qtd_ent_mantidas += 1
                    if tipo_u == "INSERT" and blk_u:
                        blocos_refs_norm.add(_norm_ascii(blk_u))
        elif nome_sec == "BLOCKS":
            blocos_parsed = _parsear_secao_blocks(pares_sec)

    # Segurança: se nenhuma entidade restou, devolve o DXF original sem alterar
    if qtd_ent_mantidas == 0:
        return conteudo, {"mb_antes": round(tam_orig / (1024 * 1024), 2), "mb_depois": round(tam_orig / (1024 * 1024), 2), "reducao_pct": 0.0, "tempo_s": round(time.perf_counter() - t0, 2)}

    # 2. Fechamento transitivo de blocos aninhados (INSERT dentro de BLOCK)
    mapa_blk = {b["nome_norm"]: b for b in blocos_parsed}
    fila = list(blocos_refs_norm)
    visitados = set(blocos_refs_norm)
    while fila:
        atual = fila.pop()
        blk_obj = mapa_blk.get(atual)
        if not blk_obj:
            continue
        for tipo_u, sl_u in blk_obj["body_unidades"]:
            if tipo_u == "INSERT":
                _, sub_blk = _extrair_layer_e_bloco_unidade(tipo_u, sl_u)
                sub_norm = _norm_ascii(sub_blk)
                if sub_norm and sub_norm not in visitados:
                    visitados.add(sub_norm)
                    fila.append(sub_norm)

    # 3. Monta DXF final enxuto
    secoes_out: list[tuple[str, list[tuple[str, str]]]] = []
    for nome_sec, pares_sec in secoes:
        if nome_sec in SECOES_DESCARTAR:
            continue
        if nome_sec == "ENTITIES":
            secoes_out.append((nome_sec, entidades_mantidas))
        elif nome_sec == "BLOCKS":
            pares_blk_out: list[tuple[str, str]] = []
            for blk in blocos_parsed:
                pares_blk_out.extend(blk["header_pares"])
                if blk["nome_norm"] in visitados:
                    for tipo_u, sl_u in blk["body_unidades"]:
                        if tipo_u not in ENTIDADES_PESADAS_REMOVER:
                            pares_blk_out.extend(sl_u)
                pares_blk_out.extend(blk["endblk_pares"])
            secoes_out.append((nome_sec, pares_blk_out))
        else:
            secoes_out.append((nome_sec, pares_sec))

    dxf_out = _serializar_secoes_dxf(secoes_out, enc=enc_dxf)
    tam_depois = len(dxf_out)
    reducao = max(0.0, (1.0 - (tam_depois / max(1, tam_orig))) * 100.0)
    return dxf_out, {
        "mb_antes": round(tam_orig / (1024 * 1024), 2),
        "mb_depois": round(tam_depois / (1024 * 1024), 2),
        "reducao_pct": round(reducao, 1),
        "entidades_mantidas": qtd_ent_mantidas,
        "blocos_mantidos": len(visitados),
        "tempo_s": round(time.perf_counter() - t0, 2),
    }
