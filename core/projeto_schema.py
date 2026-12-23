"""
Núcleo de Contrato de Dados, Multi-Pavimentos e Isolamento de Erros por Aba.

Garante compatibilidade com projetos térreos já salvos no Neon DB ou .bim.json,
ao mesmo tempo em que prepara o dicionário `dados` para:
- Múltiplos pavimentos empilhados (Térreo, 2º Pavimento, Cobertura...)
- Vazios de laje (escadas e pé-direito duplo)
- Forros de gesso complexos, iluminação (LED/spots/plafons) e HVAC (ar-condicionado)
"""

import copy
import traceback
from typing import Any, Callable

CHAVES_ELEMENTOS_PAVIMENTO = (
    "paredes",
    "esquadrias",
    "ambientes",
    "pilares",
    "vigas",
    "eletrica",
    "moveis",
    "telhados",
    "gesso_complexo",
    "iluminacao",
    "hvac",
    "vazios_laje",
)


def _bloco_pavimento_vazio(
    pav_id: str,
    nome: str,
    ordem: int,
    z_piso_base: float,
    esp_laje_piso: float,
    pe_direito_laje: float,
    esp_laje_sup: float,
    bounds_gerais: list[float] | None = None,
) -> dict[str, Any]:
    pav: dict[str, Any] = {
        "id": pav_id,
        "nome": nome,
        "ordem": int(ordem),
        "ativo": True,
        "z_piso_base": round(float(z_piso_base), 4),
        "espessura_laje_piso": round(float(esp_laje_piso), 4),
        "nivel_laje_sup": round(float(z_piso_base) + float(pe_direito_laje), 4),
        "espessura_laje_sup": round(float(esp_laje_sup), 4),
        "bounds_gerais": list(bounds_gerais or [0.0, 0.0, 8.0, 6.0]),
        "dxf_hash": "",
        "operacoes_ambientes": [],
    }
    for ch in CHAVES_ELEMENTOS_PAVIMENTO:
        pav[ch] = []
    return pav


def garantir_estrutura_projeto(dados: dict, cfg_global: dict) -> dict:
    """
    Garante que `dados` tenha todas as chaves futuras (gesso_complexo, iluminacao, hvac,
    vazios_laje, moveis) e a lista `pavimentos` sincronizada com o pavimento ativo.
    Projetos antigos (térreos) são promovidos automaticamente para `PAV_01` sem perda de dados.
    """
    for ch in CHAVES_ELEMENTOS_PAVIMENTO:
        dados.setdefault(ch, [])
    dados.setdefault("bounds_gerais", [0.0, 0.0, 8.0, 6.0])

    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    esp_piso = float(cfg_global.get("espessura_laje_piso", 0.12))
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_sup = float(cfg_global.get("espessura_laje_sup", 0.12))
    pd_laje = max(2.0, z_laje_sup - z_piso)

    if not dados.get("pavimentos"):
        pav1 = _bloco_pavimento_vazio(
            pav_id="PAV_01",
            nome="1º Pavimento (Térreo)",
            ordem=1,
            z_piso_base=z_piso,
            esp_laje_piso=esp_piso,
            pe_direito_laje=pd_laje,
            esp_laje_sup=esp_sup,
            bounds_gerais=dados["bounds_gerais"],
        )
        for ch in CHAVES_ELEMENTOS_PAVIMENTO:
            pav1[ch] = dados[ch]
        dados["pavimentos"] = [pav1]
        dados["pavimento_ativo_id"] = "PAV_01"
    else:
        for idx, p in enumerate(dados["pavimentos"], start=1):
            p.setdefault("id", f"PAV_{idx:02d}")
            p.setdefault("nome", f"{idx}º Pavimento")
            p.setdefault("ordem", idx)
            p.setdefault("ativo", True)
            p.setdefault("z_piso_base", round(z_piso + (idx - 1) * (pd_laje + esp_sup), 4))
            p.setdefault("espessura_laje_piso", esp_piso)
            p.setdefault("nivel_laje_sup", round(float(p["z_piso_base"]) + pd_laje, 4))
            p.setdefault("espessura_laje_sup", esp_sup)
            p.setdefault("bounds_gerais", list(dados["bounds_gerais"]))
            p.setdefault("dxf_hash", "")
            p.setdefault("operacoes_ambientes", [])
            for ch in CHAVES_ELEMENTOS_PAVIMENTO:
                p.setdefault(ch, [])

        ids_validos = [p["id"] for p in dados["pavimentos"]]
        if dados.get("pavimento_ativo_id") not in ids_validos:
            dados["pavimento_ativo_id"] = ids_validos[0]

        sincronizar_pavimento_ativo(dados, cfg_global)

    return dados


def obter_pavimento_ativo(dados: dict) -> dict:
    pavs = dados.get("pavimentos") or []
    alvo_id = dados.get("pavimento_ativo_id")
    for p in pavs:
        if p.get("id") == alvo_id:
            return p
    return pavs[0] if pavs else {}


def sincronizar_pavimento_ativo(dados: dict, cfg_global: dict) -> None:
    """Mantém o pavimento ativo em `dados['pavimentos']` espelhado com as listas de topo de `dados`."""
    pav = obter_pavimento_ativo(dados)
    if not pav:
        return
    for ch in CHAVES_ELEMENTOS_PAVIMENTO:
        pav[ch] = dados.setdefault(ch, [])
    pav["bounds_gerais"] = list(dados.get("bounds_gerais", pav.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])))
    pav["z_piso_base"] = round(float(cfg_global.get("nivel_piso_base", pav["z_piso_base"])), 4)
    pav["espessura_laje_piso"] = round(float(cfg_global.get("espessura_laje_piso", pav["espessura_laje_piso"])), 4)
    pav["nivel_laje_sup"] = round(float(cfg_global.get("nivel_laje_sup", pav["nivel_laje_sup"])), 4)
    pav["espessura_laje_sup"] = round(float(cfg_global.get("espessura_laje_sup", pav["espessura_laje_sup"])), 4)


def trocar_pavimento_ativo(dados: dict, cfg_global: dict, novo_pav_id: str) -> bool:
    """Salva o estado do pavimento atual e carrega o pavimento escolhido no topo de `dados`."""
    garantir_estrutura_projeto(dados, cfg_global)
    if dados.get("pavimento_ativo_id") == novo_pav_id:
        return False

    sincronizar_pavimento_ativo(dados, cfg_global)
    alvo = next((p for p in dados["pavimentos"] if p["id"] == novo_pav_id), None)
    if not alvo:
        return False

    dados["pavimento_ativo_id"] = alvo["id"]
    for ch in CHAVES_ELEMENTOS_PAVIMENTO:
        dados[ch] = alvo.setdefault(ch, [])
    dados["bounds_gerais"] = list(alvo.get("bounds_gerais", dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])))

    cfg_global["nivel_piso_base"] = float(alvo["z_piso_base"])
    cfg_global["espessura_laje_piso"] = float(alvo["espessura_laje_piso"])
    cfg_global["nivel_laje_sup"] = float(alvo["nivel_laje_sup"])
    cfg_global["espessura_laje_sup"] = float(alvo["espessura_laje_sup"])
    return True


def adicionar_pavimento_superior(
    dados: dict,
    cfg_global: dict,
    nome: str = "",
    pe_direito_laje: float = 2.90,
    espessura_laje_sup: float = 0.12,
    copiar_pilares: bool = True,
    copiar_paredes_externas: bool = False,
    ativar_imediatamente: bool = True,
) -> dict:
    """
    Cria um novo pavimento empilhado exatamente acima da laje superior do pavimento mais alto.
    Opcionalmente copia pilares (prumada estrutural) e/ou paredes como ponto de partida.
    """
    garantir_estrutura_projeto(dados, cfg_global)
    sincronizar_pavimento_ativo(dados, cfg_global)

    pavs = dados["pavimentos"]
    pav_topo = max(pavs, key=lambda p: (int(p.get("ordem", 1)), float(p.get("nivel_laje_sup", 2.90))))
    nova_ordem = max(int(p.get("ordem", 1)) for p in pavs) + 1
    novo_id = f"PAV_{nova_ordem:02d}"
    while any(p["id"] == novo_id for p in pavs):
        nova_ordem += 1
        novo_id = f"PAV_{nova_ordem:02d}"

    nome_final = (nome or f"{nova_ordem}º Pavimento").strip()[:36]
    z_base_novo = round(float(pav_topo["nivel_laje_sup"]) + float(pav_topo["espessura_laje_sup"]), 4)

    novo_pav = _bloco_pavimento_vazio(
        pav_id=novo_id,
        nome=nome_final,
        ordem=nova_ordem,
        z_piso_base=z_base_novo,
        esp_laje_piso=float(pav_topo["espessura_laje_sup"]),
        pe_direito_laje=max(2.0, float(pe_direito_laje)),
        esp_laje_sup=max(0.05, float(espessura_laje_sup)),
        bounds_gerais=pav_topo.get("bounds_gerais"),
    )

    if copiar_pilares and pav_topo.get("pilares"):
        novo_pav["pilares"] = copy.deepcopy(pav_topo["pilares"])
    if copiar_paredes_externas and pav_topo.get("paredes"):
        novo_pav["paredes"] = copy.deepcopy(pav_topo["paredes"])

    pavs.append(novo_pav)
    if ativar_imediatamente:
        trocar_pavimento_ativo(dados, cfg_global, novo_id)
    return novo_pav


def remover_pavimento(dados: dict, cfg_global: dict, pav_id: str) -> tuple[bool, str]:
    """Remove um pavimento mantendo sempre ao menos 1 pavimento no projeto."""
    garantir_estrutura_projeto(dados, cfg_global)
    pavs = dados["pavimentos"]
    if len(pavs) <= 1:
        return False, "Não é possível remover o único pavimento do projeto."
    idx = next((i for i, p in enumerate(pavs) if p["id"] == pav_id), None)
    if idx is None:
        return False, f"Pavimento '{pav_id}' não encontrado."

    removido = pavs.pop(idx)
    if dados.get("pavimento_ativo_id") == pav_id:
        novo_alvo = pavs[max(0, idx - 1)]["id"]
        dados["pavimento_ativo_id"] = ""
        trocar_pavimento_ativo(dados, cfg_global, novo_alvo)
    return True, f"Pavimento '{removido['nome']}' removido."


def recalcular_cotas_empilhadas(dados: dict, cfg_global: dict) -> None:
    """Alinha automaticamente o piso de cada pavimento superior ao topo da laje do pavimento abaixo."""
    garantir_estrutura_projeto(dados, cfg_global)
    sincronizar_pavimento_ativo(dados, cfg_global)
    pavs = sorted(dados["pavimentos"], key=lambda p: int(p.get("ordem", 1)))
    for i in range(1, len(pavs)):
        abaixo = pavs[i - 1]
        atual = pavs[i]
        pd_atual = max(2.0, float(atual["nivel_laje_sup"]) - float(atual["z_piso_base"]))
        novo_z0 = round(float(abaixo["nivel_laje_sup"]) + float(abaixo["espessura_laje_sup"]), 4)
        atual["z_piso_base"] = novo_z0
        atual["espessura_laje_piso"] = float(abaixo["espessura_laje_sup"])
        atual["nivel_laje_sup"] = round(novo_z0 + pd_atual, 4)

    pav_ativo = obter_pavimento_ativo(dados)
    if pav_ativo:
        cfg_global["nivel_piso_base"] = float(pav_ativo["z_piso_base"])
        cfg_global["espessura_laje_piso"] = float(pav_ativo["espessura_laje_piso"])
        cfg_global["nivel_laje_sup"] = float(pav_ativo["nivel_laje_sup"])
        cfg_global["espessura_laje_sup"] = float(pav_ativo["espessura_laje_sup"])


def listar_resumo_pavimentos(dados: dict) -> list[dict]:
    """Resumo estruturado dos pavimentos para exibição em seletores e tabelas."""
    out = []
    for p in sorted(dados.get("pavimentos", []), key=lambda x: int(x.get("ordem", 1))):
        z0 = float(p.get("z_piso_base", 0.0))
        z1 = float(p.get("nivel_laje_sup", 2.90))
        out.append(
            {
                "id": p["id"],
                "nome": p["nome"],
                "ordem": int(p.get("ordem", 1)),
                "ativo": bool(p.get("ativo", True)),
                "z_piso_base": z0,
                "nivel_laje_sup": z1,
                "pe_direito": round(z1 - z0, 3),
                "espessura_laje_sup": float(p.get("espessura_laje_sup", 0.12)),
                "qtd_ambientes": len(p.get("ambientes", [])),
                "qtd_esquadrias": sum(1 for e in p.get("esquadrias", []) if e.get("ativa", True)),
                "qtd_moveis": sum(1 for m in p.get("moveis", []) if m.get("ativo", True)),
            }
        )
    return out


def executar_aba_segura(st_mod, titulo_aba: str, fn: Callable, *args, **kwargs):
    """
    Executa a renderização de uma aba isolando exceções:
    se uma alteração experimental falhar em uma aba, as demais continuam operando normalmente.
    """
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        st_mod.error(f"Erro isolado na aba **{titulo_aba}**: `{type(exc).__name__}: {exc}`")
        with st_mod.expander("Detalhes técnicos do erro (não afetou as demais abas)", expanded=False):
            st_mod.code(traceback.format_exc(), language="python")
        return None
