import json
import os
import psycopg2
import streamlit as st


def _obter_dsn() -> str | None:
    try:
        if "DATABASE_URL" in st.secrets:
            return st.secrets["DATABASE_URL"]
        if "neon" in st.secrets and "url" in st.secrets["neon"]:
            return st.secrets["neon"]["url"]
    except Exception:
        pass
    return os.environ.get("DATABASE_URL")


def db_disponivel() -> bool:
    return bool(_obter_dsn())


def _conectar():
    dsn = _obter_dsn()
    if not dsn:
        raise RuntimeError("DATABASE_URL não configurada em st.secrets ou variável de ambiente.")
    return psycopg2.connect(dsn)


def inicializar_tabela() -> tuple[bool, str]:
    if not db_disponivel():
        return False, "Neon não configurado (modo local ativo)."
    try:
        with _conectar() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS projetos_vistas_bim (
                        id SERIAL PRIMARY KEY,
                        nome TEXT UNIQUE NOT NULL,
                        dados_json JSONB NOT NULL,
                        atualizado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                    """
                )
            conn.commit()
        return True, "Tabela sincronizada no Neon."
    except Exception as exc:
        return False, f"Erro ao inicializar Neon: {exc}"


def salvar_projeto_neon(nome: str, payload: dict) -> tuple[bool, str]:
    nome_limpo = (nome or "").strip()
    if not nome_limpo:
        return False, "Informe um nome válido para o projeto."
    try:
        inicializar_tabela()
        with _conectar() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO projetos_vistas_bim (nome, dados_json, atualizado_em)
                    VALUES (%s, %s::jsonb, CURRENT_TIMESTAMP)
                    ON CONFLICT (nome)
                    DO UPDATE SET
                        dados_json = EXCLUDED.dados_json,
                        atualizado_em = CURRENT_TIMESTAMP;
                    """,
                    (nome_limpo, json.dumps(payload, ensure_ascii=False)),
                )
            conn.commit()
        return True, f"Projeto '{nome_limpo}' salvo no Neon com sucesso."
    except Exception as exc:
        return False, f"Falha ao salvar no Neon: {exc}"


def listar_projetos_neon() -> list[dict]:
    if not db_disponivel():
        return []
    try:
        inicializar_tabela()
        with _conectar() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT nome, to_char(atualizado_em, 'DD/MM/YYYY HH24:MI')
                    FROM projetos_vistas_bim
                    ORDER BY atualizado_em DESC;
                    """
                )
                return [{"nome": r[0], "atualizado_em": r[1]} for r in cur.fetchall()]
    except Exception:
        return []


def carregar_projeto_neon(nome: str) -> dict | None:
    if not db_disponivel():
        return None
    try:
        with _conectar() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT dados_json FROM projetos_vistas_bim WHERE nome = %s;",
                    (nome,),
                )
                row = cur.fetchone()
                if not row:
                    return None
                return row[0] if isinstance(row[0], dict) else json.loads(row[0])
    except Exception:
        return None


def excluir_projeto_neon(nome: str) -> tuple[bool, str]:
    try:
        with _conectar() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM projetos_vistas_bim WHERE nome = %s;", (nome,))
            conn.commit()
        return True, f"Projeto '{nome}' excluído do Neon."
    except Exception as exc:
        return False, f"Erro ao excluir projeto: {exc}"