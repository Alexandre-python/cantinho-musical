import streamlit as st
import streamlit.components.v1 as components

# Deve ser o primeiro comando Streamlit do aplicativo.
st.set_page_config(
    page_title="Cantinho Musical",
    layout="wide"
)

import json
import os
from supabase import create_client
from datetime import datetime, date, time
from zoneinfo import ZoneInfo
from uuid import uuid4

try:
    from streamlit_js_eval import (
        get_local_storage,
        remove_local_storage,
        set_local_storage,
    )
except Exception:  # pragma: no cover - app funciona sem persistência
    get_local_storage = None
    remove_local_storage = None
    set_local_storage = None


# ============================================================
# CONFIGURAÇÃO E VISUAL
# ============================================================

BUCKET = "cantinho-musical"


def mostrar_logo(largura=220):
    """Mostra a logo das Aulas de Piano com Isabela, se o arquivo existir."""
    import os as _os
    caminho = _os.path.join(_os.path.dirname(__file__), "logo.jpg")
    if _os.path.exists(caminho):
        colunas = st.columns([1, 2, 1])
        with colunas[1]:
            st.image(caminho, width=largura)
FUSO = ZoneInfo("America/Sao_Paulo")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@600;700&display=swap');

:root {
    --cream:#F7F4ED;
    --paper:#FFFEFB;
    --sage:#87977B;
    --sage-dark:#596B50;
    --ink:#343A32;
    --muted:#777D72;
    --line:#E8E4D9;
}

.stApp {
    background:var(--cream);
    color:var(--ink);
    font-family:'DM Sans',sans-serif;
}

[data-testid="stHeader"] {
    background:rgba(247,244,237,.92);
}

[data-testid="stSidebar"] {
    background:#EEECE2;
    border-right:1px solid var(--line);
}

h1,h2,h3 {
    color:var(--ink);
    font-family:'Playfair Display',Georgia,serif;
}

[data-testid="stMetric"] {
    background:var(--paper);
    border:1px solid var(--line);
    border-radius:16px;
    padding:15px 18px;
}

[data-testid="stMetricValue"] {
    color:var(--sage-dark);
    font-weight:700;
}

.stButton>button,
.stFormSubmitButton>button {
    background:var(--sage-dark);
    color:white;
    border:0;
    border-radius:10px;
    font-weight:600;
}

.stButton>button:hover,
.stFormSubmitButton>button:hover {
    background:#46563F;
    color:white;
    border:0;
}

.stTextInput input,
.stTextArea textarea,
.stNumberInput input,
[data-baseweb="select"]>div {
    background:var(--paper);
    border-radius:10px;
    border-color:var(--line);
}

[data-testid="stExpander"] {
    background:var(--paper);
    border:1px solid var(--line);
    border-radius:12px;
}

.block-container {
    padding-top:2rem;
    padding-bottom:3rem;
    max-width:1400px;
}

.cm-muted {
    color:#777D72;
    font-size:.9rem;
}
</style>
""", unsafe_allow_html=True)


# ============================================================
# SUPABASE
# ============================================================

def conectar_supabase():
    url = os.environ.get("SUPABASE_URL") or st.secrets["SUPABASE_URL"]
    chave = os.environ.get("SUPABASE_KEY") or st.secrets["SUPABASE_KEY"]
    return create_client(url, chave)


try:
    supabase = conectar_supabase()
except Exception as erro:
    st.error("Não foi possível conectar ao Supabase.")
    st.caption(
        "Confira se .streamlit/secrets.toml contém SUPABASE_URL e SUPABASE_KEY."
    )
    st.code(str(erro))
    st.stop()


# ============================================================
# SESSÃO E COOKIES
# ============================================================

# Sessão guardada só no session_state (sem componente de cookies).
# O EncryptedCookieManager recarregava a cada clique e descartava o
# envio dos formulários: o app mostrava "executando" e nada salvava,
# sem nem chegar requisição ao Supabase. Sem ele, o login dura
# enquanto a aba estiver aberta.

CHAVE_COOKIE = "sessao_supabase"


def salvar_sessao_persistente(sessao):
    if sessao is None:
        raise ValueError("O Supabase não retornou uma sessão válida.")

    dados = {
        "access_token": sessao.access_token,
        "refresh_token": sessao.refresh_token
    }
    st.session_state["access_token"] = dados["access_token"]
    st.session_state["refresh_token"] = dados["refresh_token"]
    # Guarda no navegador para o login sobreviver ao F5 / fechar a aba.
    # Grava com JS direto (sem retorno): o componente com retorno era
    # descartado pelo rerun do login antes de gravar, e renderizado a
    # cada execução roubava cliques/trocas de aluno.
    try:
        components.html(
            "<script>localStorage.setItem("
            + json.dumps(CHAVE_COOKIE)
            + ", "
            + json.dumps(json.dumps(dados))
            + ");</script>",
            height=0,
        )
    except Exception:
        pass



def formatar_data(valor):
    """Data/hora do banco (UTC) em formato brasileiro, horário de Brasília."""
    if not valor:
        return ""
    try:
        momento = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        if momento.tzinfo is None:
            momento = momento.replace(tzinfo=FUSO)
        return momento.astimezone(FUSO).strftime("%d/%m/%Y às %H:%M")
    except Exception:
        return str(valor)

def consultar_tabela(tabela, ordem=None, descendente=False):
    consulta = supabase.table(tabela).select("*")
    if ordem:
        consulta = consulta.order(ordem, desc=descendente)
    return consulta.execute().data or []


def carregar_perfil(id_usuario):
    resultado = (
        supabase.table("profiles")
        .select("id, role")
        .eq("id", id_usuario)
        .single()
        .execute()
    )
    return resultado.data


def restaurar_sessao():
    """Restaura o JWT no cliente Supabase em cada execução do Streamlit.

    Depois do login, os tokens ficam no session_state e o cookie só é
    lido na abertura do app. Ler o cookie a cada rerun fazia o clique
    em formulários se perder enquanto o componente recarregava.
    """
    access_token = st.session_state.get("access_token")
    refresh_token = st.session_state.get("refresh_token")
    if access_token and refresh_token:
        dados_cookie = json.dumps({
            "access_token": access_token,
            "refresh_token": refresh_token
        })
    elif get_local_storage is not None:
        try:
            dados_cookie = get_local_storage(CHAVE_COOKIE, component_key="ler_sessao_local")
        except Exception:
            dados_cookie = None
    else:
        dados_cookie = None
    if not dados_cookie:
        st.session_state.pop("usuario_id", None)
        st.session_state.pop("email_usuario", None)
        st.session_state.pop("perfil_supabase", None)
        return False

    try:
        dados = json.loads(dados_cookie)
        access_token = dados.get("access_token")
        refresh_token = dados.get("refresh_token")

        if not access_token or not refresh_token:
            raise ValueError("O cookie de sessão está incompleto.")

        resposta = supabase.auth.set_session(
            access_token,
            refresh_token
        )

        usuario = getattr(resposta, "user", None)
        sessao_atualizada = getattr(resposta, "session", None)

        if usuario is None:
            usuario = supabase.auth.get_user().user

        if usuario is None:
            raise ValueError("Não foi possível recuperar o usuário autenticado.")

        perfil = carregar_perfil(usuario.id)

        if not perfil or perfil.get("role") not in ["teacher", "family", "admin"]:
            raise ValueError("O usuário não possui um perfil autorizado.")

        if sessao_atualizada is not None:
            salvar_sessao_persistente(sessao_atualizada)

        st.session_state["usuario_id"] = usuario.id
        st.session_state["email_usuario"] = usuario.email
        st.session_state["perfil_supabase"] = perfil
        st.session_state.pop("erro_restauracao_sessao", None)

        return True

    except Exception as erro:
        st.session_state.pop("usuario_id", None)
        st.session_state.pop("email_usuario", None)
        st.session_state.pop("perfil_supabase", None)
        st.session_state["erro_restauracao_sessao"] = str(erro)
        return False


def encerrar_sessao():
    try:
        supabase.auth.sign_out()
    except Exception:
        pass

    for chave in ["sessao_supabase", "perfil_supabase", "usuario_id", "email_usuario", "access_token", "refresh_token", "_sessao_salva_local"]:
        st.session_state.pop(chave, None)
    try:
        components.html(
            "<script>localStorage.removeItem(" + json.dumps(CHAVE_COOKIE) + ");</script>",
            height=0,
        )
    except Exception:
        pass

    st.rerun()


def usuario_id():
    return st.session_state["usuario_id"]


# ============================================================
# UTILITÁRIOS
# ============================================================

def tratar_erro(mensagem, erro):
    st.error(mensagem)
    st.exception(erro)


def guardar_feedback(mensagem, tipo="success"):
    st.session_state["cm_feedback"] = {
        "mensagem": mensagem,
        "tipo": tipo
    }


def mostrar_feedback():
    feedback = st.session_state.pop("cm_feedback", None)
    if feedback:
        funcao = getattr(st, feedback.get("tipo", "success"), st.success)
        funcao(feedback.get("mensagem", "Operação concluída."))


def estado_vazio(mensagem):
    st.info(mensagem)


def cabecalho(titulo, descricao=None):
    st.title(titulo)
    if descricao:
        st.caption(descricao)


def status_badge(status):
    st.markdown(f"**Status:** `{status or 'Pendente'}`")


def barra_progresso(total, concluidos):
    if total <= 0:
        st.progress(0)
        st.caption("Ainda não há atividades para acompanhar.")
        return
    percentual = int((concluidos / total) * 100)
    st.progress(percentual / 100)
    st.caption(f"{percentual}% concluído — {concluidos} de {total}")


def nome_seguro(nome):
    nome = nome.replace(" ", "_")
    return "".join(
        caractere if caractere.isalnum() or caractere in ".-_" else "_"
        for caractere in nome
    )


def enviar_arquivo(arquivo, caminho):
    if arquivo is None:
        return None
    supabase.storage.from_(BUCKET).upload(
        caminho,
        arquivo.getvalue(),
        file_options={"content-type": arquivo.type or "application/octet-stream"}
    )
    return caminho


def link_arquivo(caminho):
    if not caminho:
        return None
    try:
        resposta = supabase.storage.from_(BUCKET).create_signed_url(caminho, 3600)
        if isinstance(resposta, dict):
            return (
                resposta.get("signedURL")
                or resposta.get("signedUrl")
                or resposta.get("signed_url")
            )
        return (
            getattr(resposta, "signed_url", None)
            or getattr(resposta, "signedURL", None)
        )
    except Exception:
        return None


def mostrar_link_arquivo(caminho, texto="Abrir arquivo"):
    url = link_arquivo(caminho)
    if url:
        st.link_button(texto, url)
    else:
        st.caption("Arquivo indisponível ou sem permissão de acesso.")


def remover_arquivos_aluno(id_aluno):
    """Remove arquivos diretamente armazenados na pasta do aluno."""
    try:
        armazenamento = supabase.storage.from_(BUCKET)
        arquivos = armazenamento.list(id_aluno)
        caminhos = [
            f"{id_aluno}/{arquivo['name']}"
            for arquivo in arquivos
            if arquivo.get("name")
        ]
        if caminhos:
            armazenamento.remove(caminhos)
        return True
    except Exception:
        return False


def obter_familias():
    return consultar_tabela("families", "name")


def obter_alunos():
    return consultar_tabela("students", "name")


def obter_materiais():
    return consultar_tabela("materials", "title")


def obter_tarefas():
    return consultar_tabela("tasks", "created_at", True)


def obter_eventos():
    return consultar_tabela("events", "event_date")


def mapa_familias(familias):
    return {f["id"]: f for f in familias}


def mapa_alunos(alunos):
    return {a["id"]: a for a in alunos}


def cadastrar_familia_no_banco(nome, responsavel, contato):
    """Insere a família na tabela 'families' sem conta de acesso vinculada.

    account_user_id é a conta de login DA FAMÍLIA, não a da professora.
    Ele fica NULL no cadastro e só é preenchido depois, na vinculação
    manual. Enviar o UUID da professora vinculava a 1ª família a ela e
    fazia a 2ª violar a UNIQUE families_account_user_id_key.
    """
    payload = {
        "name": nome.strip(),
        "responsible": responsavel.strip() or None,
        "contact": contato.strip() or ""
    }
    return supabase.table("families").insert(payload).execute()


# ============================================================
# 1. VISÃO GERAL DA PROFESSORA
# ============================================================


# ============================================================
# NOTIFICAÇÕES (mensagens e avisos não lidos)
# ============================================================

def mensagens_nao_lidas(family_id=None):
    """Mensagens recebidas (de outra pessoa) ainda não lidas."""
    try:
        consulta = (
            supabase.table("messages")
            .select("*")
            .is_("read_at", "null")
            .neq("sender_user_id", usuario_id())
            .order("created_at", desc=True)
        )
        if family_id:
            consulta = consulta.eq("family_id", family_id)
        return consulta.execute().data or []
    except Exception:
        return []


def marcar_mensagens_lidas(family_id):
    """Marca como lidas as mensagens recebidas de uma família."""
    try:
        supabase.table("messages").update(
            {"read_at": datetime.now(FUSO).isoformat()}
        ).eq("family_id", family_id).neq(
            "sender_user_id", usuario_id()
        ).is_("read_at", "null").execute()
    except Exception:
        pass


def avisos_nao_lidos():
    """Avisos do mural que o usuário atual ainda não abriu."""
    try:
        avisos = (
            supabase.table("notices")
            .select("*")
            .order("created_at", desc=True)
            .execute()
            .data or []
        )
        leituras = (
            supabase.table("notice_reads")
            .select("notice_id")
            .eq("user_id", usuario_id())
            .execute()
            .data or []
        )
        lidos = {leitura["notice_id"] for leitura in leituras}
        return [aviso for aviso in avisos if aviso["id"] not in lidos]
    except Exception:
        return []


def marcar_avisos_lidos(avisos):
    try:
        for aviso in avisos:
            supabase.table("notice_reads").upsert(
                {"notice_id": aviso["id"], "user_id": usuario_id()}
            ).execute()
    except Exception:
        pass


def mostrar_notificacoes_professora():
    nao_lidas = mensagens_nao_lidas()
    st.subheader(f"🔔 Notificações ({len(nao_lidas)})")
    if not nao_lidas:
        estado_vazio("Nenhuma mensagem nova das famílias.")
        return
    familias = {f["id"]: f["name"] for f in obter_familias()}
    for mensagem in nao_lidas[:10]:
        nome = familias.get(mensagem.get("family_id"), "Família")
        st.markdown(
            f"**{nome}**  \n{mensagem.get('body', '')}  \n"
            f"<span class='cm-muted'>{formatar_data(mensagem.get('created_at', ''))}</span>",
            unsafe_allow_html=True
        )
        st.divider()
    st.caption("Abra a conversa em Mensagens para responder e marcar como lida.")




def mostrar_imagem_aviso(aviso):
    caminho = aviso.get("image_path")
    if caminho:
        url = link_arquivo(caminho)
        if url:
            st.image(url, use_container_width=True)

def mostrar_mural_destaque():
    """Mural de avisos em destaque no Painel geral da família."""
    st.subheader("📌 Mural de avisos")
    try:
        avisos = (
            supabase.table("notices")
            .select("*")
            .order("created_at", desc=True)
            .limit(3)
            .execute()
            .data or []
        )
    except Exception:
        avisos = []
    if not avisos:
        estado_vazio("Nenhum aviso no mural por enquanto.")
        return
    for aviso in avisos:
        with st.container(border=True):
            st.markdown(f"**{aviso.get('title', 'Aviso')}**")
            mostrar_imagem_aviso(aviso)
            st.write(aviso.get("body") or "")
            st.caption(formatar_data(aviso.get("created_at", "")))

def mostrar_notificacoes_familia(familia):
    nao_lidas = mensagens_nao_lidas(familia["id"])
    avisos = avisos_nao_lidos()
    total = len(nao_lidas) + len(avisos)
    st.subheader(f"🔔 Notificações ({total})")
    if total == 0:
        estado_vazio("Nenhuma novidade por aqui.")
        return
    for mensagem in nao_lidas[:10]:
        st.markdown(
            f"**Professora**  \n{mensagem.get('body', '')}  \n"
            f"<span class='cm-muted'>{formatar_data(mensagem.get('created_at', ''))}</span>",
            unsafe_allow_html=True
        )
        st.divider()
    for aviso in avisos[:10]:
        mostrar_imagem_aviso(aviso)
        st.markdown(
            f"**Aviso: {aviso.get('title', '')}**  \n{aviso.get('body', '')}  \n"
            f"<span class='cm-muted'>{formatar_data(aviso.get('created_at', ''))}</span>",
            unsafe_allow_html=True
        )
        st.divider()
    st.caption("Abra Mensagens ou Avisos para ver tudo e marcar como lido.")


def pagina_inicio_professora():
    cabecalho(
        "Bom dia, professora!",
        "Aqui está o resumo do Cantinho Musical."
    )

    familias = obter_familias()
    alunos = obter_alunos()
    materiais = obter_materiais()
    tarefas = obter_tarefas()
    eventos = obter_eventos()
    assignments = consultar_tabela("assignments")

    concluidos = sum(1 for a in assignments if a.get("status") == "Aprendi!")
    pendentes = sum(1 for t in tarefas if t.get("status") != "Concluída")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Alunos", len(alunos))
    c2.metric("Famílias", len(familias))
    c3.metric("Materiais", len(materiais))
    c4.metric("Atividades pendentes", pendentes)

    st.divider()
    mostrar_notificacoes_professora()
    st.divider()
    coluna1, coluna2 = st.columns([1.2, 1])

    with coluna1:
        st.subheader("Progresso do repertório")
        if assignments:
            barra_progresso(len(assignments), concluidos)
            st.caption(f"{concluidos} música(s) marcada(s) como aprendida(s).")
        else:
            estado_vazio("Ainda não há músicas atribuídas.")

        st.subheader("Alunos recentes")
        for aluno in alunos[:6]:
            familia = next((f for f in familias if f["id"] == aluno.get("family_id")), None)
            nome_familia = familia["name"] if familia else "Família não localizada"
            st.markdown(
                f"**{aluno['name']}**  \n<span class='cm-muted'>{nome_familia}</span>",
                unsafe_allow_html=True
            )

    with coluna2:
        st.subheader("Próximos eventos")
        hoje = datetime.now(FUSO)
        futuros = []
        for evento in eventos:
            try:
                valor_data = evento.get("event_date")
                if not valor_data:
                    continue
                data_evento = datetime.fromisoformat(valor_data.replace("Z", "+00:00"))
                if data_evento.tzinfo is None:
                    data_evento = data_evento.replace(tzinfo=FUSO)
                data_evento = data_evento.astimezone(FUSO)
                if data_evento >= hoje:
                    futuros.append(evento)
            except Exception:
                continue

        if futuros:
            for evento in futuros[:5]:
                st.markdown(
                    f"**{evento['title']}**  \n<span class='cm-muted'>{formatar_data(evento['event_date'])}</span>",
                    unsafe_allow_html=True
                )
        else:
            estado_vazio("Nenhum evento futuro cadastrado.")

        st.subheader("Atividades que precisam de atenção")
        atividades_pendentes = [t for t in tarefas if t.get("status") != "Concluída"]
        if atividades_pendentes:
            for tarefa in atividades_pendentes:
                aluno = next((a for a in alunos if a["id"] == tarefa.get("student_id")), None)
                nome = aluno["name"] if aluno else "Aluno"
                st.write(f"• **{tarefa['title']}** — {nome}")
        else:
            estado_vazio("Nenhuma atividade pendente.")


# ============================================================
# 2. FAMÍLIAS E ALUNOS — CADASTRAR, EDITAR E EXCLUIR
# ============================================================

def pagina_familias_alunos():
    cabecalho(
        "Famílias e alunos",
        "Cadastre, edite e exclua os registros de famílias e estudantes."
    )
    mostrar_feedback()

    familias = obter_familias()
    alunos = obter_alunos()

    aba_familias, aba_alunos = st.tabs(["Famílias", "Alunos"])

    with aba_familias:
        st.subheader("Cadastrar família")

        with st.form("form_familia", clear_on_submit=True):
            nome = st.text_input("Nome da família")
            responsavel = st.text_input("Nome do responsável")
            contato = st.text_input("Telefone ou e-mail")
            salvar = st.form_submit_button("Salvar família", use_container_width=True)

        if salvar:
            if not nome.strip():
                st.error("Informe o nome da família.")
            else:
                try:
                    resultado = cadastrar_familia_no_banco(nome, responsavel, contato)

                    if not resultado.data:
                        raise Exception(
                            "O Supabase não retornou o registro criado. "
                            "Confira as políticas RLS da tabela families."
                        )

                    guardar_feedback(f'Família "{nome.strip()}" cadastrada com sucesso!')
                    st.rerun()

                except Exception as erro:
                    tratar_erro("Erro ao cadastrar família.", erro)

        st.divider()
        st.subheader("Famílias cadastradas")

        if not familias:
            estado_vazio("Nenhuma família cadastrada.")

        for familia in familias:
            filhos = [a for a in alunos if a.get("family_id") == familia["id"]]

            with st.expander(f'{familia["name"]} — {len(filhos)} aluno(s)'):
                st.caption("Edite os dados da família e do responsável nos campos abaixo.")

                with st.form(f"form_editar_familia_{familia['id']}"):
                    novo_nome_familia = st.text_input(
                        "Nome da família",
                        value=familia.get("name") or "",
                        key=f"editar_nome_familia_{familia['id']}"
                    )
                    novo_responsavel = st.text_input(
                        "Responsável",
                        value=familia.get("responsible") or "",
                        key=f"editar_responsavel_{familia['id']}"
                    )
                    novo_contato = st.text_input(
                        "Telefone ou e-mail",
                        value=familia.get("contact") or "",
                        key=f"editar_contato_{familia['id']}"
                    )
                    salvar_edicao_familia = st.form_submit_button(
                        "Salvar alterações da família",
                        use_container_width=True
                    )

                if salvar_edicao_familia:
                    if not novo_nome_familia.strip():
                        st.error("O nome da família não pode ficar vazio.")
                    else:
                        try:
                            supabase.table("families").update({
                                "name": novo_nome_familia.strip(),
                                "responsible": novo_responsavel.strip() or None,
                                "contact": novo_contato.strip() or ""
                            }).eq("id", familia["id"]).execute()
                            guardar_feedback("Dados da família atualizados com sucesso.")
                            st.rerun()
                        except Exception as erro:
                            tratar_erro("Não foi possível atualizar a família.", erro)

                st.divider()
                st.write("**Alunos vinculados**")
                if filhos:
                    for filho in filhos:
                        st.write(f"• {filho['name']}")
                else:
                    st.caption("Nenhum aluno vinculado.")

                st.divider()
                st.write("**Vincular conta de acesso da família**")
                st.caption(
                    "Crie primeiro o usuário em Supabase → Authentication → Users. "
                    "Depois informe aqui o UUID desse usuário."
                )
                uid = st.text_input(
                    "UUID do usuário no Supabase",
                    value=familia.get("account_user_id") or "",
                    key=f"uid_familia_{familia['id']}"
                )
                if st.button("Vincular/atualizar conta", key=f"vincular_{familia['id']}"):
                    if not uid.strip():
                        st.error("Informe o UUID do usuário.")
                    else:
                        try:
                            supabase.table("families").update({
                                "account_user_id": uid.strip()
                            }).eq("id", familia["id"]).execute()
                            guardar_feedback("Conta da família vinculada/atualizada.")
                            st.rerun()
                        except Exception as erro:
                            tratar_erro("Não foi possível vincular a conta.", erro)

                st.divider()
                st.warning(
                    "A exclusão remove a família, seus alunos, repertórios, "
                    "atividades, mensagens, avisos individuais e histórico vinculado."
                )
                confirmar_familia = st.checkbox(
                    f"Confirmo que desejo excluir permanentemente {familia['name']}",
                    key=f"confirmar_exclusao_familia_{familia['id']}"
                )
                if st.button(
                    "Excluir família permanentemente",
                    key=f"excluir_familia_{familia['id']}",
                    type="secondary"
                ):
                    if not confirmar_familia:
                        st.error("Marque a confirmação antes de excluir.")
                    else:
                        try:
                            with st.spinner("Excluindo família e registros vinculados..."):
                                supabase.rpc(
                                    "excluir_familia_completa",
                                    {"p_family_id": familia["id"]}
                                ).execute()

                            falha_arquivos = False
                            for filho in filhos:
                                if not remover_arquivos_aluno(filho["id"]):
                                    falha_arquivos = True

                            verificacao = (
                                supabase.table("families")
                                .select("id")
                                .eq("id", familia["id"])
                                .execute()
                            )
                            if verificacao.data:
                                st.error(
                                    "O banco não confirmou a exclusão: a família ainda existe."
                                )
                            else:
                                mensagem = f'A família "{familia["name"]}" foi excluída.'
                                if falha_arquivos:
                                    mensagem += " Alguns arquivos podem continuar no Storage."
                                if familia.get("account_user_id"):
                                    mensagem += " A conta de autenticação da família permanece ativa no Supabase."
                                guardar_feedback(mensagem)
                                st.rerun()

                        except Exception as erro:
                            tratar_erro(
                                "Não foi possível excluir a família. Confira a função SQL excluir_familia_completa(uuid).",
                                erro
                            )

    with aba_alunos:
        st.subheader("Cadastrar aluno")

        if not familias:
            estado_vazio("Cadastre uma família antes de cadastrar um aluno.")
        else:
            opcoes_familia = {f["name"]: f["id"] for f in familias}
            with st.form("form_aluno", clear_on_submit=True):
                nome_aluno = st.text_input("Nome do aluno")
                familia_nome = st.selectbox("Família responsável", list(opcoes_familia.keys()))
                idade = st.number_input("Idade", min_value=1, max_value=100, value=8)
                observacoes = st.text_area(
                    "Observações",
                    placeholder="Informações importantes sobre o aluno."
                )
                salvar_aluno = st.form_submit_button("Salvar aluno", use_container_width=True)

            if salvar_aluno:
                if not nome_aluno.strip():
                    st.error("Informe o nome do aluno.")
                else:
                    try:
                        supabase.table("students").insert({
                            "family_id": opcoes_familia[familia_nome],
                            "name": nome_aluno.strip(),
                            "age": int(idade),
                            "notes": observacoes.strip() or ""
                        }).execute()
                        guardar_feedback("Aluno cadastrado com sucesso.")
                        st.rerun()
                    except Exception as erro:
                        tratar_erro("Erro ao cadastrar aluno.", erro)

        st.divider()
        st.subheader("Alunos cadastrados")

        if not alunos:
            estado_vazio("Nenhum aluno cadastrado.")

        for aluno in alunos:
            familia_atual = next(
                (f for f in familias if f["id"] == aluno.get("family_id")),
                None
            )
            nome_familia = familia_atual["name"] if familia_atual else "Família não localizada"

            with st.expander(f'{aluno["name"]} — {nome_familia}'):
                opcoes_familia_edicao = {f["name"]: f["id"] for f in familias}
                nomes_familia = list(opcoes_familia_edicao.keys())
                nome_familia_atual = (
                    nome_familia
                    if nome_familia in nomes_familia
                    else (nomes_familia[0] if nomes_familia else None)
                )

                with st.form(f"form_editar_aluno_{aluno['id']}"):
                    novo_nome = st.text_input(
                        "Nome do aluno",
                        value=aluno.get("name") or "",
                        key=f"editar_nome_aluno_{aluno['id']}"
                    )
                    nova_idade = st.number_input(
                        "Idade",
                        min_value=1,
                        max_value=100,
                        value=int(aluno.get("age") or 8),
                        key=f"editar_idade_aluno_{aluno['id']}"
                    )
                    novas_notas = st.text_area(
                        "Observações",
                        value=aluno.get("notes") or "",
                        key=f"editar_notas_aluno_{aluno['id']}"
                    )
                    if nomes_familia:
                        nova_familia_nome = st.selectbox(
                            "Família responsável",
                            nomes_familia,
                            index=nomes_familia.index(nome_familia_atual),
                            key=f"editar_familia_aluno_{aluno['id']}"
                        )
                    else:
                        nova_familia_nome = None
                    salvar_edicao_aluno = st.form_submit_button(
                        "Salvar alterações do aluno",
                        use_container_width=True
                    )

                if salvar_edicao_aluno:
                    if not novo_nome.strip():
                        st.error("O nome do aluno não pode ficar vazio.")
                    elif not nova_familia_nome:
                        st.error("Selecione uma família responsável.")
                    else:
                        try:
                            supabase.table("students").update({
                                "name": novo_nome.strip(),
                                "age": int(nova_idade),
                                "notes": novas_notas.strip() or "",
                                "family_id": opcoes_familia_edicao[nova_familia_nome]
                            }).eq("id", aluno["id"]).execute()
                            guardar_feedback("Cadastro do aluno atualizado com sucesso.")
                            st.rerun()
                        except Exception as erro:
                            tratar_erro("Não foi possível atualizar o aluno.", erro)

                st.divider()
                confirmar_aluno = st.checkbox(
                    f"Confirmo que desejo excluir {aluno['name']}",
                    key=f"confirmar_exclusao_aluno_{aluno['id']}"
                )
                if st.button(
                    "Excluir aluno permanentemente",
                    key=f"excluir_aluno_{aluno['id']}",
                    type="secondary"
                ):
                    if not confirmar_aluno:
                        st.error("Marque a confirmação antes de excluir.")
                    else:
                        try:
                            with st.spinner("Excluindo aluno e registros vinculados..."):
                                supabase.table("assignments").delete().eq(
                                    "student_id", aluno["id"]
                                ).execute()
                                supabase.table("tasks").delete().eq(
                                    "student_id", aluno["id"]
                                ).execute()
                                arquivos_removidos = remover_arquivos_aluno(aluno["id"])
                                supabase.table("students").delete().eq(
                                    "id", aluno["id"]
                                ).execute()

                            verificacao = (
                                supabase.table("students")
                                .select("id")
                                .eq("id", aluno["id"])
                                .execute()
                            )
                            if verificacao.data:
                                st.error("O aluno ainda aparece cadastrado no banco.")
                            else:
                                mensagem = f'O aluno "{aluno["name"]}" foi excluído.'
                                if not arquivos_removidos:
                                    mensagem += " Alguns arquivos podem continuar no Storage."
                                guardar_feedback(mensagem)
                                st.rerun()
                        except Exception as erro:
                            tratar_erro("Não foi possível excluir o aluno.", erro)


# ============================================================
# 3. BIBLIOTECA DE MATERIAIS
# ============================================================

def pagina_biblioteca():
    cabecalho(
        "Biblioteca de materiais",
        "Guarde PDFs e vídeos para reutilizar nas aulas."
    )

    st.subheader("Adicionar material")
    with st.form("form_material", clear_on_submit=True):
        titulo = st.text_input("Título do material")
        categoria = st.selectbox(
            "Categoria",
            ["Repertório", "Técnica", "Teoria musical", "Exercício", "Partitura", "Outros"]
        )
        tipo = st.selectbox("Tipo de material", ["PDF", "Vídeo"])
        descricao = st.text_area("Descrição ou orientação")
        arquivo = st.file_uploader(
            "Selecione o arquivo",
            type=["pdf", "mp4", "mov", "webm", "m4v"]
        )
        salvar_material = st.form_submit_button("Enviar para biblioteca", use_container_width=True)

    if salvar_material:
        if not titulo.strip() or not arquivo:
            st.error("Informe o título e selecione um arquivo.")
        else:
            extensao = arquivo.name.rsplit(".", 1)[-1].lower()
            extensoes_video = ["mp4", "mov", "webm", "m4v"]
            if tipo == "PDF" and extensao != "pdf":
                st.error("Você selecionou PDF. Envie um arquivo com extensão .pdf.")
            elif tipo == "Vídeo" and extensao not in extensoes_video:
                st.error("Você selecionou Vídeo. Envie um arquivo de vídeo válido.")
            else:
                caminho = "biblioteca/" + str(uuid4()) + "_" + nome_seguro(arquivo.name)
                try:
                    enviar_arquivo(arquivo, caminho)
                    supabase.table("materials").insert({
                        "title": titulo.strip(),
                        "category": categoria,
                        "kind": tipo,
                        "file_path": caminho,
                        "description": descricao.strip() or None
                    }).execute()
                    st.success("Material guardado na biblioteca.")
                    st.rerun()
                except Exception as erro:
                    tratar_erro("Não foi possível salvar o material.", erro)

    st.divider()
    st.subheader("Materiais disponíveis")
    materiais = obter_materiais()
    if not materiais:
        estado_vazio("A biblioteca ainda está vazia.")

    for material in materiais:
        with st.expander(f'{material["title"]} — {material.get("kind") or "Material"}'):
            st.write("Categoria:", material.get("category") or "Não informada")
            st.write("Descrição:", material.get("description") or "Sem descrição")
            mostrar_link_arquivo(material.get("file_path"), "Abrir material")


# ============================================================
# 4. REPERTÓRIO INDIVIDUAL
# ============================================================

def pagina_repertorio():
    cabecalho(
        "Repertório dos alunos",
        "Escolha uma música da biblioteca e atribua ao aluno."
    )
    alunos = obter_alunos()
    materiais = obter_materiais()

    if not alunos:
        estado_vazio("Cadastre um aluno primeiro.")
        return
    if not materiais:
        estado_vazio("Adicione materiais à biblioteca primeiro.")
        return

    alunos_opcoes = {a["name"]: a["id"] for a in alunos}
    materiais_opcoes = {
        f'{m["title"]} — {m.get("kind") or "Material"}': m["id"]
        for m in materiais
    }

    st.subheader("Atribuir música")
    with st.form("form_repertorio", clear_on_submit=True):
        aluno_nome = st.selectbox("Aluno", list(alunos_opcoes.keys()))
        material_nome = st.selectbox("Música ou material", list(materiais_opcoes.keys()))
        nota = st.text_area(
            "Orientação para o aluno",
            placeholder="Ex.: praticar os compassos 1 a 8."
        )
        atribuir = st.form_submit_button("Adicionar ao repertório", use_container_width=True)

    if atribuir:
        try:
            supabase.table("assignments").insert({
                "student_id": alunos_opcoes[aluno_nome],
                "material_id": materiais_opcoes[material_nome],
                "status": "Pendente",
                "teacher_note": nota.strip() or None
            }).execute()
            st.success("Material atribuído ao aluno.")
            st.rerun()
        except Exception as erro:
            tratar_erro("Não foi possível atribuir o material.", erro)

    st.divider()
    st.subheader("Repertório atual")
    assignments = consultar_tabela("assignments")
    mapa_a = mapa_alunos(alunos)
    mapa_m = {m["id"]: m for m in materiais}

    if not assignments:
        estado_vazio("Nenhuma música atribuída ainda.")

    for item in assignments:
        aluno = mapa_a.get(item.get("student_id"), {})
        material = mapa_m.get(item.get("material_id"), {})
        with st.expander(f'{aluno.get("name", "Aluno")} — {material.get("title", "Material não localizado")}'):
            status_badge(item.get("status"))
            st.write("Orientação:", item.get("teacher_note") or "Nenhuma orientação.")
            opcoes_status = ["Pendente", "Praticando", "Aprendi!"]
            status_atual = item.get("status") or "Pendente"
            novo_status = st.selectbox(
                "Atualizar progresso",
                opcoes_status,
                index=opcoes_status.index(status_atual) if status_atual in opcoes_status else 0,
                key=f'status_repertorio_{item["id"]}'
            )
            if st.button("Salvar progresso", key=f'salvar_status_{item["id"]}'):
                try:
                    supabase.table("assignments").update({"status": novo_status}).eq(
                        "id", item["id"]
                    ).execute()
                    st.success("Progresso atualizado.")
                    st.rerun()
                except Exception as erro:
                    tratar_erro("Erro ao atualizar progresso.", erro)


# ============================================================
# 5. HISTÓRICO DE PROGRESSO
# ============================================================

def pagina_progresso_professora():
    cabecalho(
        "Histórico de progresso",
        "Acompanhe as mudanças de status do repertório."
    )
    try:
        historico = consultar_tabela("progress_logs", "created_at", True)
    except Exception as erro:
        st.error("A tabela de histórico ainda não está configurada no Supabase.")
        st.caption("Confira se a tabela progress_logs e suas políticas foram criadas.")
        st.exception(erro)
        return

    alunos = obter_alunos()
    materiais = obter_materiais()
    assignments = consultar_tabela("assignments")
    mapa_a = mapa_alunos(alunos)
    mapa_m = {m["id"]: m for m in materiais}
    mapa_assignments = {a["id"]: a for a in assignments}

    if not historico:
        estado_vazio(
            "Ainda não há mudanças registradas. O histórico será preenchido "
            "quando o progresso das músicas mudar."
        )
        return

    for registro in historico:
        atribuicao = mapa_assignments.get(registro.get("assignment_id"), {})
        aluno = mapa_a.get(registro.get("student_id"), {})
        material = mapa_m.get(atribuicao.get("material_id"), {})
        st.markdown(
            f"**{aluno.get('name', 'Aluno')}** — {material.get('title', 'Música')}  \n"
            f"{registro.get('previous_status') or 'Início'} → **{registro.get('new_status')}**  \n"
            f"<span class='cm-muted'>{formatar_data(registro.get('created_at', ''))}</span>",
            unsafe_allow_html=True
        )
        st.divider()


# ============================================================
# 6. ATIVIDADES E TAREFAS
# ============================================================

def pagina_atividades_professora():
    cabecalho(
        "Atividades para casa",
        "Envie exercícios, instruções, prazos e arquivos."
    )
    alunos = obter_alunos()
    if not alunos:
        estado_vazio("Cadastre um aluno primeiro.")
        return

    opcoes = {a["name"]: a["id"] for a in alunos}
    with st.form("form_tarefa", clear_on_submit=True):
        titulo = st.text_input("Nome da atividade")
        aluno_nome = st.selectbox("Aluno", list(opcoes.keys()))
        descricao = st.text_area("Instruções")
        prazo = st.date_input("Prazo de entrega", value=None)
        arquivo = st.file_uploader(
            "Anexo (opcional)",
            type=["pdf", "mp4", "mov", "webm", "m4v"]
        )
        salvar = st.form_submit_button("Criar atividade", use_container_width=True)

    if salvar:
        if not titulo.strip():
            st.error("Informe o nome da atividade.")
        else:
            id_tarefa = str(uuid4())
            caminho = None
            try:
                if arquivo:
                    caminho = opcoes[aluno_nome] + "/" + id_tarefa + "_" + nome_seguro(arquivo.name)
                    enviar_arquivo(arquivo, caminho)
                supabase.table("tasks").insert({
                    "id": id_tarefa,
                    "student_id": opcoes[aluno_nome],
                    "title": titulo.strip(),
                    "description": descricao.strip() or None,
                    "due_date": prazo.isoformat() if prazo else None,
                    "file_path": caminho,
                    "status": "Pendente"
                }).execute()
                st.success("Atividade criada.")
                st.rerun()
            except Exception as erro:
                tratar_erro("Não foi possível criar a atividade.", erro)

    st.divider()
    st.subheader("Atividades cadastradas")
    tarefas = obter_tarefas()
    mapa_a = mapa_alunos(alunos)
    if not tarefas:
        estado_vazio("Nenhuma atividade cadastrada.")

    for tarefa in tarefas:
        aluno = mapa_a.get(tarefa.get("student_id"), {})
        with st.expander(f'{tarefa["title"]} — {aluno.get("name", "Aluno")}'):
            st.write("Instruções:", tarefa.get("description") or "Sem instruções.")
            st.write("Prazo:", tarefa.get("due_date") or "Não definido")
            status_badge(tarefa.get("status"))
            if tarefa.get("file_path"):
                mostrar_link_arquivo(tarefa["file_path"], "Abrir anexo")


# ============================================================
# 7. MENSAGENS
# ============================================================

def pagina_mensagens_professora():
    cabecalho(
        "Comunicação com as famílias",
        "Envie mensagens individuais e acompanhe as conversas."
    )
    familias = obter_familias()
    if not familias:
        estado_vazio("Cadastre uma família primeiro.")
        return

    opcoes = {f["name"]: f["id"] for f in familias}
    familia_nome = st.selectbox("Selecione a família", list(opcoes.keys()))
    familia_id = opcoes[familia_nome]
    mensagens = (
        supabase.table("messages")
        .select("*")
        .eq("family_id", familia_id)
        .order("created_at")
        .execute()
        .data or []
    )
    marcar_mensagens_lidas(familia_id)
    st.subheader(f"Conversa — {familia_nome}")
    for mensagem in mensagens:
        remetente = "Professora" if mensagem.get("sender_user_id") == usuario_id() else "Família"
        st.markdown(
            f"**{remetente}**  \n{mensagem['body']}  \n"
            f"<span class='cm-muted'>{formatar_data(mensagem.get('created_at', ''))}</span>",
            unsafe_allow_html=True
        )
        st.divider()

    with st.form("form_mensagem_professora", clear_on_submit=True):
        texto = st.text_area("Nova mensagem", placeholder="Escreva sua mensagem...")
        enviar = st.form_submit_button("Enviar mensagem", use_container_width=True)
    if enviar:
        if not texto.strip():
            st.error("Escreva uma mensagem.")
        else:
            try:
                supabase.table("messages").insert({
                    "family_id": familia_id,
                    "sender_user_id": usuario_id(),
                    "body": texto.strip()
                }).execute()
                st.success("Mensagem enviada.")
                st.rerun()
            except Exception as erro:
                tratar_erro("Não foi possível enviar a mensagem.", erro)


# ============================================================
# 8. MURAL DE AVISOS
# ============================================================

def pagina_mural_professora():
    cabecalho(
        "Mural de avisos",
        "Compartilhe comunicados gerais ou individuais."
    )
    familias = obter_familias()
    with st.form("form_aviso", clear_on_submit=True):
        titulo = st.text_input("Título do aviso")
        corpo = st.text_area("Mensagem")
        imagem = st.file_uploader(
            "Imagem do aviso (opcional)",
            type=["png", "jpg", "jpeg", "webp"]
        )
        destino = st.radio(
            "Quem deve receber?",
            ["Todas as famílias", "Uma família específica"],
            horizontal=True
        )
        familia_id = None
        if destino == "Uma família específica":
            if familias:
                familia_nomes = {f["name"]: f["id"] for f in familias}
                nome_familia = st.selectbox("Família", list(familia_nomes.keys()))
                familia_id = familia_nomes[nome_familia]
            else:
                st.warning("Cadastre uma família primeiro.")
        publicar = st.form_submit_button("Publicar aviso", use_container_width=True)

    if publicar:
        if not titulo.strip() or not corpo.strip():
            st.error("Preencha o título e a mensagem.")
        elif destino == "Uma família específica" and not familia_id:
            st.error("Selecione uma família.")
        else:
            try:
                id_aviso = str(uuid4())
                caminho_imagem = None
                if imagem:
                    caminho_imagem = "notices/" + id_aviso + "_" + nome_seguro(imagem.name)
                    enviar_arquivo(imagem, caminho_imagem)
                supabase.table("notices").insert({
                    "id": id_aviso,
                    "title": titulo.strip(),
                    "body": corpo.strip(),
                    "audience": "all" if destino == "Todas as famílias" else "family",
                    "family_id": familia_id,
                    "image_path": caminho_imagem
                }).execute()
                st.success("Aviso publicado.")
                st.rerun()
            except Exception as erro:
                tratar_erro("Não foi possível publicar o aviso.", erro)

    st.divider()
    st.subheader("Avisos publicados")
    avisos = consultar_tabela("notices", "created_at")
    if not avisos:
        estado_vazio("Nenhum aviso publicado.")
    familia_por_id = mapa_familias(familias)
    for aviso in reversed(avisos):
        if aviso.get("audience") == "all":
            destino_texto = "Todas as famílias"
        else:
            familia = familia_por_id.get(aviso.get("family_id"), {})
            destino_texto = familia.get("name", "Família específica")
        with st.expander(aviso["title"]):
            mostrar_imagem_aviso(aviso)
            st.write(aviso["body"])
            st.caption(f"Destinatário: {destino_texto}")


# ============================================================
# 9. CALENDÁRIO
# ============================================================

def pagina_calendario_professora():
    cabecalho(
        "Calendário",
        "Organize aulas, apresentações e outros eventos."
    )
    with st.form("form_evento", clear_on_submit=True):
        titulo = st.text_input("Nome do evento")
        descricao = st.text_area("Descrição")
        dia = st.date_input("Data", value=date.today())
        horario = st.time_input("Horário", value=time(9, 0))
        salvar = st.form_submit_button("Adicionar ao calendário", use_container_width=True)

    if salvar:
        if not titulo.strip():
            st.error("Informe o nome do evento.")
        else:
            try:
                data_hora = datetime.combine(dia, horario).replace(tzinfo=FUSO)
                supabase.table("events").insert({
                    "title": titulo.strip(),
                    "description": descricao.strip() or None,
                    "event_date": data_hora.isoformat()
                }).execute()
                st.success("Evento adicionado.")
                st.rerun()
            except Exception as erro:
                tratar_erro("Não foi possível salvar o evento.", erro)

    st.divider()
    st.subheader("Eventos cadastrados")
    eventos = obter_eventos()
    if not eventos:
        estado_vazio("Nenhum evento cadastrado.")
    for evento in eventos:
        with st.expander(f'{evento["title"]} — {formatar_data(evento.get("event_date", ""))}'):
            st.write(evento.get("description") or "Sem descrição.")


# ============================================================
# PAINEL COMPLETO DA PROFESSORA
# ============================================================


def painel_admin():
    cabecalho(
        "Painel do administrador",
        "Visão geral do Cantinho Musical: famílias, alunos e logins."
    )
    familias = obter_familias()
    alunos = obter_alunos()
    vinculadas = [f for f in familias if f.get("account_user_id")]
    sem_login = [f for f in familias if not f.get("account_user_id")]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Famílias", len(familias))
    c2.metric("Alunos", len(alunos))
    c3.metric("Famílias com login", len(vinculadas))
    c4.metric("Sem login ainda", len(sem_login))

    st.divider()
    mostrar_notificacoes_professora()

    st.divider()
    st.subheader("Famílias e logins")
    alunos_por_familia = {}
    for aluno in alunos:
        alunos_por_familia.setdefault(aluno.get("family_id"), []).append(aluno["name"])
    for familia in familias:
        status = "✅ login vinculado" if familia.get("account_user_id") else "⚠️ sem login"
        nomes = ", ".join(alunos_por_familia.get(familia["id"], [])) or "nenhum aluno"
        with st.expander(f"{familia['name']} — {status}"):
            st.write("Responsável:", familia.get("responsible") or "não informado")
            st.write("Contato:", familia.get("contact") or "não informado")
            st.write("Alunos:", nomes)
            with st.form(f"admin_editar_familia_{familia['id']}"):
                novo_nome = st.text_input("Nome da família", value=familia["name"])
                novo_responsavel = st.text_input(
                    "Responsável", value=familia.get("responsible") or ""
                )
                novo_contato = st.text_input(
                    "Contato (e-mail)", value=familia.get("contact") or ""
                )
                salvar = st.form_submit_button("Salvar alterações")
            if salvar:
                try:
                    supabase.table("families").update({
                        "name": novo_nome.strip(),
                        "responsible": novo_responsavel.strip() or None,
                        "contact": novo_contato.strip() or None,
                    }).eq("id", familia["id"]).execute()
                    st.success("Família atualizada.")
                    st.rerun()
                except Exception as erro:
                    tratar_erro("Não foi possível atualizar a família.", erro)

    st.divider()
    st.subheader("Área da professora")
    st.caption(
        "Como administrador, você também acessa todas as telas da professora "
        "pelo menu ao lado, na opção Painel da professora."
    )


def painel_professora():
    paginas = {
        "Visão geral": pagina_inicio_professora,
        "Famílias e alunos": pagina_familias_alunos,
        "Biblioteca": pagina_biblioteca,
        "Repertório": pagina_repertorio,
        "Progresso": pagina_progresso_professora,
        "Atividades": pagina_atividades_professora,
        "Mensagens": pagina_mensagens_professora,
        "Mural de avisos": pagina_mural_professora,
        "Calendário": pagina_calendario_professora
    }
    with st.sidebar:
        st.markdown("## Cantinho Musical")
        st.caption("PAINEL DA PROFESSORA")
        escolha = st.radio(
            "Navegação",
            list(paginas.keys()),
            label_visibility="collapsed",
            key="pagina_professora"
        )
        st.divider()
        st.caption("Área administrativa")
    paginas[escolha]()


# ============================================================
# ÁREA DA FAMÍLIA
# ============================================================

def pagina_familia():
    cabecalho(
        "Meu Cantinho Musical",
        "Acompanhe as músicas e atividades da sua família."
    )

    familias = (
        supabase.table("families")
        .select("*")
        .eq("account_user_id", usuario_id())
        .execute()
        .data or []
    )
    if not familias:
        st.warning(
            "Sua conta ainda não foi vinculada a uma família. "
            "Peça à professora para concluir o vínculo."
        )
        st.stop()

    familia = (
        st.selectbox("Escolha sua família", familias, format_func=lambda f: f["name"])
        if len(familias) > 1
        else familias[0]
    )

    alunos = (
        supabase.table("students")
        .select("*")
        .eq("family_id", familia["id"])
        .order("name")
        .execute()
        .data or []
    )
    if not alunos:
        estado_vazio("A professora ainda não cadastrou alunos nesta família.")
        st.stop()

    alunos_por_id = {a["id"]: a for a in alunos}
    # Botões de escolha (radio) em vez de selectbox: a troca de aluno
    # atualiza a tela na hora, sem ficar preso no aluno anterior.
    aluno_id_escolhido = st.radio(
        "Quem vai estudar hoje?",
        list(alunos_por_id.keys()),
        format_func=lambda aluno_id: alunos_por_id[aluno_id]["name"],
        horizontal=True,
        key="aluno_selecionado_id"
    )
    aluno = alunos_por_id[aluno_id_escolhido]
    st.markdown("---")
    menu = st.radio(
        "Seu espaço",
        ["Painel geral", "Meu repertório", "Atividades", "Avisos", "Mensagens", "Calendário"],
        horizontal=True,
        label_visibility="collapsed",
        key="menu_familia"
    )
    aluno_id = aluno["id"]

    if menu == "Painel geral":
        st.subheader(f"Olá, {aluno['name']}!")
        assignments = (
            supabase.table("assignments").select("*").eq("student_id", aluno_id).execute().data or []
        )
        tarefas = (
            supabase.table("tasks").select("*").eq("student_id", aluno_id).execute().data or []
        )
        total = len(assignments)
        aprendidas = sum(1 for a in assignments if a.get("status") == "Aprendi!")
        concluidas = sum(1 for t in tarefas if t.get("status") == "Concluída")
        c1, c2, c3 = st.columns(3)
        c1.metric("Músicas", total)
        c2.metric("Aprendidas", aprendidas)
        c3.metric("Atividades concluídas", concluidas)
        mostrar_mural_destaque()
        mostrar_notificacoes_familia(familia)
        st.subheader("Sua trilha musical")
        barra_progresso(total, aprendidas)
        st.info("Entre em Meu repertório para continuar praticando as músicas escolhidas pela professora.")

    elif menu == "Meu repertório":
        st.subheader("Meu repertório")
        assignments = (
            supabase.table("assignments").select("*").eq("student_id", aluno_id).execute().data or []
        )
        if not assignments:
            estado_vazio("A professora ainda não adicionou músicas ao repertório.")
        for item in assignments:
            material = None
            if item.get("material_id"):
                resultado = (
                    supabase.table("materials").select("*").eq("id", item["material_id"]).limit(1).execute()
                )
                material = resultado.data[0] if resultado.data else None
            nome = material["title"] if material else "Material"
            with st.expander(nome):
                st.write("Orientação da professora:", item.get("teacher_note") or "Nenhuma orientação.")
                if material:
                    st.write("Descrição:", material.get("description") or "Sem descrição.")
                    mostrar_link_arquivo(material.get("file_path"), "Abrir PDF ou vídeo")
                st.write("**Como está seu progresso?**")
                opcoes_status = ["Pendente", "Praticando", "Aprendi!"]
                status_atual = item.get("status") or "Pendente"
                status_novo = st.selectbox(
                    "Meu progresso",
                    opcoes_status,
                    index=opcoes_status.index(status_atual) if status_atual in opcoes_status else 0,
                    key=f'familia_status_{item["id"]}'
                )
                if st.button("Salvar meu progresso", key=f'familia_salvar_{item["id"]}'):
                    try:
                        supabase.table("assignments").update({"status": status_novo}).eq(
                            "id", item["id"]
                        ).execute()
                        st.success("Progresso atualizado!")
                        st.rerun()
                    except Exception as erro:
                        tratar_erro("Não foi possível atualizar o progresso.", erro)

    elif menu == "Atividades":
        st.subheader("Atividades para casa")
        tarefas = (
            supabase.table("tasks").select("*").eq("student_id", aluno_id)
            .order("created_at", desc=True).execute().data or []
        )
        if not tarefas:
            estado_vazio("Nenhuma atividade enviada ainda.")
        for tarefa in tarefas:
            with st.expander(tarefa["title"]):
                st.write(tarefa.get("description") or "Sem instruções.")
                st.write("Prazo:", tarefa.get("due_date") or "Não definido")
                if tarefa.get("file_path"):
                    mostrar_link_arquivo(tarefa["file_path"], "Abrir material da atividade")
                status_opcoes = ["Pendente", "Em andamento", "Concluída"]
                status_atual = tarefa.get("status") or "Pendente"
                status_novo = st.selectbox(
                    "Status da atividade",
                    status_opcoes,
                    index=status_opcoes.index(status_atual) if status_atual in status_opcoes else 0,
                    key=f'familia_tarefa_{tarefa["id"]}'
                )
                if st.button("Atualizar atividade", key=f'familia_atualizar_tarefa_{tarefa["id"]}'):
                    try:
                        supabase.table("tasks").update({"status": status_novo}).eq(
                            "id", tarefa["id"]
                        ).execute()
                        st.success("Atividade atualizada.")
                        st.rerun()
                    except Exception as erro:
                        tratar_erro("Não foi possível atualizar a atividade.", erro)

    elif menu == "Avisos":
        st.subheader("Mural de avisos")
        avisos = (
            supabase.table("notices").select("*").order("created_at", desc=True).execute().data or []
        )
        if not avisos:
            estado_vazio("Nenhum aviso disponível.")
        marcar_avisos_lidos(avisos)
        for aviso in avisos:
            with st.expander(aviso["title"]):
                mostrar_imagem_aviso(aviso)
                st.write(aviso["body"])
                st.caption(formatar_data(aviso.get("created_at", "")))

    elif menu == "Mensagens":
        st.subheader("Conversar com a professora")
        mensagens = (
            supabase.table("messages").select("*").eq("family_id", familia["id"])
            .order("created_at").execute().data or []
        )
        marcar_mensagens_lidas(familia["id"])
        for mensagem in mensagens:
            remetente = "Você" if mensagem.get("sender_user_id") == usuario_id() else "Professora"
            st.markdown(
                f"**{remetente}**  \n{mensagem['body']}  \n"
                f"<span class='cm-muted'>{formatar_data(mensagem.get('created_at', ''))}</span>",
                unsafe_allow_html=True
            )
            st.divider()
        with st.form("familia_enviar_mensagem", clear_on_submit=True):
            texto = st.text_area("Escreva sua mensagem", placeholder="Digite aqui...")
            enviar = st.form_submit_button("Enviar", use_container_width=True)
        if enviar:
            if not texto.strip():
                st.error("Escreva uma mensagem.")
            else:
                try:
                    supabase.table("messages").insert({
                        "family_id": familia["id"],
                        "sender_user_id": usuario_id(),
                        "body": texto.strip()
                    }).execute()
                    st.success("Mensagem enviada.")
                    st.rerun()
                except Exception as erro:
                    tratar_erro("Não foi possível enviar a mensagem.", erro)

    elif menu == "Calendário":
        st.subheader("Calendário")
        eventos = (
            supabase.table("events").select("*").order("event_date").execute().data or []
        )
        if not eventos:
            estado_vazio("Nenhum evento cadastrado.")
        for evento in eventos:
            with st.expander(f'{evento["title"]} — {formatar_data(evento["event_date"])}'):
                st.write(evento.get("description") or "Sem descrição.")


# ============================================================
# LOGIN E CONTROLE DE ACESSO
# ============================================================

st.title("Cantinho Musical")

# O link padrão do Supabase volta com os tokens no fragmento (#...) da URL,
# que o Streamlit não lê no servidor. Este script move o fragmento para
# parâmetros de consulta (?...) uma única vez.
import streamlit.components.v1 as components
components.html(
    """
    <script>
    (function() {
      try {
        var loc = window.parent.location;
        if (loc.hash && loc.hash.indexOf("type=recovery") !== -1 && loc.search.indexOf("access_token") === -1) {
          loc.replace(loc.pathname + "?" + loc.hash.substring(1));
        }
      } catch (e) {}
    })();
    </script>
    """,
    height=0,
)

# Link de definição/recuperação de senha enviado por e-mail pelo Supabase.
# O template de e-mail aponta para o app com ?token_hash=...&type=recovery
token_hash = st.query_params.get("token_hash")
access_token = st.query_params.get("access_token")
refresh_token = st.query_params.get("refresh_token")
tipo_link = st.query_params.get("type")
if (token_hash or access_token) and tipo_link in ("recovery", "invite", "signup", "magiclink"):
    st.subheader("Definir senha")
    st.caption("Escolha a senha que você vai usar para entrar no Cantinho Musical.")
    with st.form("form_definir_senha"):
        nova_senha = st.text_input("Nova senha", type="password")
        confirmar_senha = st.text_input("Confirmar nova senha", type="password")
        definir = st.form_submit_button("Definir senha e entrar", use_container_width=True)
    if definir:
        if len(nova_senha) < 8:
            st.error("A senha precisa ter pelo menos 8 caracteres.")
        elif nova_senha != confirmar_senha:
            st.error("As senhas não conferem.")
        else:
            try:
                if token_hash:
                    resposta = supabase.auth.verify_otp({
                        "token_hash": token_hash,
                        "type": tipo_link
                    })
                else:
                    resposta = supabase.auth.set_session(access_token, refresh_token)
                if resposta.session is None or resposta.user is None:
                    raise ValueError("Link inválido ou expirado. Peça um novo e-mail.")
                supabase.auth.update_user({"password": nova_senha})
                perfil = carregar_perfil(resposta.user.id)
                if not perfil or perfil.get("role") not in ["teacher", "family", "admin"]:
                    raise ValueError("Este usuário não possui um perfil autorizado.")
                salvar_sessao_persistente(resposta.session)
                st.session_state["usuario_id"] = resposta.user.id
                st.session_state["email_usuario"] = resposta.user.email
                st.session_state["perfil_supabase"] = perfil
                st.query_params.clear()
                st.success("Senha definida! Entrando...")
                st.rerun()
            except Exception as erro:
                st.error("Não foi possível definir a senha. O link pode ter expirado.")
                st.caption(str(erro))
    st.stop()

autenticado = restaurar_sessao()

if not autenticado:
    erro_restauracao = st.session_state.pop("erro_restauracao_sessao", None)
    if erro_restauracao:
        st.warning("Não foi possível restaurar a sessão salva. Faça login novamente.")
        st.caption(f"Detalhe técnico: {erro_restauracao}")

    st.caption("Seu espaço para aprender música.")
    with st.form("form_login"):
        email = st.text_input("E-mail")
        senha = st.text_input("Senha", type="password")
        entrar = st.form_submit_button("Entrar", use_container_width=True)

    if entrar:
        if not email.strip() or not senha:
            st.error("Informe o e-mail e a senha.")
        else:
            try:
                resposta = supabase.auth.sign_in_with_password({
                    "email": email.strip(),
                    "password": senha
                })
                if resposta.session is None:
                    raise ValueError("O Supabase não retornou uma sessão válida.")
                perfil = carregar_perfil(resposta.user.id)
                if not perfil or perfil.get("role") not in ["teacher", "family", "admin"]:
                    raise ValueError("Este usuário não possui um perfil autorizado.")
                salvar_sessao_persistente(resposta.session)
                st.session_state["usuario_id"] = resposta.user.id
                st.session_state["email_usuario"] = resposta.user.email
                st.session_state["perfil_supabase"] = perfil
                st.rerun()
            except Exception as erro:
                st.error("Não foi possível entrar. Confira e-mail, senha e perfil.")
                st.caption(str(erro))

    st.divider()
    with st.expander("Primeiro acesso ou esqueci minha senha"):
        st.caption(
            "Informe seu e-mail para receber um código de 6 dígitos. "
            "Depois digite o código e escolha sua senha."
        )
        email_codigo = st.text_input("E-mail para receber o código", key="email_codigo")
        if st.button("Enviar código para meu e-mail", use_container_width=True):
            if not email_codigo.strip():
                st.error("Informe seu e-mail.")
            else:
                try:
                    supabase.auth.sign_in_with_otp({
                        "email": email_codigo.strip(),
                        "options": {"should_create_user": False}
                    })
                    st.success("Código enviado! Confira sua caixa de entrada e o spam.")
                except Exception as erro:
                    st.error("Não foi possível enviar o código. Confira o e-mail.")
                    st.caption(str(erro))
        with st.form("form_codigo_senha"):
            codigo = st.text_input("Código de 6 dígitos recebido por e-mail")
            nova_senha_codigo = st.text_input("Nova senha", type="password", key="nova_senha_codigo")
            confirmar_codigo = st.text_input("Confirmar nova senha", type="password", key="confirmar_codigo")
            definir_codigo = st.form_submit_button("Definir senha e entrar", use_container_width=True)
        if definir_codigo:
            if not email_codigo.strip() or not codigo.strip():
                st.error("Informe o e-mail e o código recebido.")
            elif len(nova_senha_codigo) < 8:
                st.error("A senha precisa ter pelo menos 8 caracteres.")
            elif nova_senha_codigo != confirmar_codigo:
                st.error("As senhas não conferem.")
            else:
                try:
                    resposta = supabase.auth.verify_otp({
                        "email": email_codigo.strip(),
                        "token": codigo.strip(),
                        "type": "email"
                    })
                    if resposta.session is None or resposta.user is None:
                        raise ValueError("Código inválido ou expirado. Peça um novo código.")
                    supabase.auth.update_user({"password": nova_senha_codigo})
                    perfil = carregar_perfil(resposta.user.id)
                    if not perfil or perfil.get("role") not in ["teacher", "family", "admin"]:
                        raise ValueError("Este usuário não possui um perfil autorizado.")
                    salvar_sessao_persistente(resposta.session)
                    st.session_state["usuario_id"] = resposta.user.id
                    st.session_state["email_usuario"] = resposta.user.email
                    st.session_state["perfil_supabase"] = perfil
                    st.success("Senha definida! Entrando...")
                    st.rerun()
                except Exception as erro:
                    st.error("Não foi possível definir a senha. Confira o código.")
                    st.caption(str(erro))
    st.stop()


# ============================================================
# USUÁRIO AUTENTICADO E SEPARAÇÃO DE PAINÉIS
# ============================================================

perfil = st.session_state.get("perfil_supabase", {})
if not perfil or perfil.get("role") not in ["teacher", "family", "admin"]:
    st.error("Acesso bloqueado. Seu perfil não possui autorização.")
    st.stop()

with st.sidebar:
    st.markdown("## Cantinho Musical")
    if perfil.get("role") == "admin":
        st.caption("ÁREA DO ADMINISTRADOR")
    elif perfil.get("role") == "teacher":
        st.caption("ÁREA DA PROFESSORA")
    else:
        st.caption("ÁREA DA FAMÍLIA")
    st.write(st.session_state.get("email_usuario", ""))
    st.divider()
    if st.button("Sair da conta", use_container_width=True):
        encerrar_sessao()

if perfil.get("role") == "admin":
    visao = st.sidebar.radio(
        "Visão",
        ["Painel do administrador", "Painel da professora"],
        key="visao_admin"
    )
    if visao == "Painel do administrador":
        painel_admin()
    else:
        painel_professora()
elif perfil.get("role") == "teacher":
    painel_professora()
elif perfil.get("role") == "family":
    pagina_familia()
else:
    st.error("Acesso bloqueado. Seu perfil não possui autorização.")
