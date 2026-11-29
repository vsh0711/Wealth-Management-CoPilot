"""Assemble the agent from the project's files. No model is loaded."""

from copilot import paths
from copilot.agent.agent import Agent
from copilot.agent.settings import load_agent_settings
from copilot.agent.store import Store
from copilot.agent.tools import Tools
from copilot.config import load_settings
from copilot.domain.auth import STARTER_SESSIONS, TEST_SESSIONS, SessionStore
from copilot.domain.dataset import load_dataset
from copilot.ingest.events import EVENTS_DB
from copilot.retrieval.documents import load_corpus
from copilot.retrieval.versions import IN_FORCE, document_states, load_links

STORE_FILE = paths.ARTIFACTS_DIR / "agent" / "actions.sqlite"


def in_force(documents: dict, sessions, reference_date):
    """A function giving the documents in force that a session may read."""
    links = load_links(documents)

    def states(session_id: str) -> dict:
        found = document_states(documents, links, reference_date)
        return {d: s for d, s in found.items() if s in IN_FORCE
                and sessions.authorize_document(session_id, documents[d].acl).allowed}

    return states


def build_agent(store=None, sessions=None, data=None) -> Agent:
    project = load_settings()
    sessions = sessions or SessionStore.load(STARTER_SESSIONS, TEST_SESSIONS)
    data = data or load_dataset()
    documents = load_corpus()
    settings = load_agent_settings()
    tools = Tools(data, sessions, documents,
                  in_force(documents, sessions, project.reference_date),
                  retries=settings["limits"]["read_retries"], events_db=EVENTS_DB)
    return Agent(settings, tools, store or Store(STORE_FILE),
                 today=project.reference_date)
