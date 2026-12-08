"""Claim extraction via cached LLM provider with a generic, domain-agnostic fallback."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from app.config import Settings
from app.engine.prompts import render_prompt
from app.llm.errors import LLMError
from app.llm.providers import LLMProvider
from app.store.models import ExtractedClaim, ExtractionResponse

EXTRACT_PROMPT_FILE = "extract_claims.txt"

# Sentence splitter that avoids breaking on decimal/dotted version tokens (e.g. 1.2.4)
# or common title abbreviations (Dr., Prof., Mr., Ms., Mrs., St., Jr., Sr.).
_SENTENCE_SPLIT_RE = re.compile(
    r"(?<!\d)(?<!\bDr)(?<!\bProf)(?<!\bMr)(?<!\bMs)(?<!\bMrs)(?<!\bSt)(?<!\bJr)(?<!\bSr)\.(?:\s+|$)|;\s+|\n+",
    re.IGNORECASE,
)

# Leading English articles stripped from entity/object phrases.
_LEADING_ARTICLE_RE = re.compile(r"^(?:the|a|an)\s+", re.IGNORECASE)

# Trailing dependency clause ("which depends on X" / "that depends on X").
_DEPENDS_CLAUSE_RE = re.compile(
    r"\s+(?:which|that)\s+depends\s+on\s+(.+)$", re.IGNORECASE
)

# Leading and trailing scope qualifiers ("In <scope>, ..." / "... in <scope>").
_LEADING_SCOPE_RE = re.compile(
    r"^(?:in|for|on)\s+([a-z0-9_\-]+)\s*,\s*(.+)$", re.IGNORECASE
)
_TRAILING_SCOPE_RE = re.compile(
    r"^(.+?)\s+(?:in|for|on)\s+([a-z0-9_\-]+)$", re.IGNORECASE
)

# Generic English negation rewrites preserving the underlying positive triple.
_NEGATION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bno\s+longer\s+", re.IGNORECASE), ""),
    (re.compile(r"\bstopped\s+using\s+", re.IGNORECASE), "uses "),
    (re.compile(r"\b(?:is\s+not|isn't)\s+using\s+", re.IGNORECASE), "uses "),
    (re.compile(r"\b(?:is\s+not|isn't)\s+running\s+", re.IGNORECASE), "runs "),
    (re.compile(r"\b(?:does\s+not|doesn't|do\s+not|don't)\s+", re.IGNORECASE), ""),
    (re.compile(r"\b(?:is\s+not|isn't)\s+", re.IGNORECASE), "is "),
]

# Pattern A: version/runtime adoption verbs ("X uses/migrated to/runs Tool 1.2.3").
_ADOPTION_SVO_RE = re.compile(
    r"^(?P<subject>.+?)\s+"
    r"(?P<verb>migrated\s+to|upgraded\s+to|downgraded\s+to|switched\s+to|moved\s+to|"
    r"updated\s+to|is\s+using|is\s+running|runs\s+on|uses|use|runs|run)\s+"
    r"(?P<object>.+?)$",
    re.IGNORECASE,
)

# Generic "<ToolName> <VersionIdentifier>" detector inside an object phrase.
_VERSION_OBJECT_RE = re.compile(
    r"^(?P<tool>[A-Za-z][A-Za-z0-9+#\-]*)\s+"
    r"(?P<version>v?\d+(?:\.\d+)*(?:-[A-Za-z0-9.\-]+)?)$"
)

# Pattern B: package/library requirement verbs ("X needs pip package foo").
_PACKAGE_SVO_RE = re.compile(
    r"^(?P<subject>.+?)\s+"
    r"(?P<verb>needs|need|requires|require|depends\s+on|depend\s+on|"
    r"imports|import|installs|install|uses|use)\s+"
    r"(?:(?:pip|npm|apt|brew|cargo|gem|maven|conda|go)\s+)?"
    r"(?:package|library|module|crate|gem)\s+"
    r"(?P<object>.+?)$",
    re.IGNORECASE,
)

# Pattern C: general declarative English transitive/relational verbs.
_GENERAL_SVO_RE = re.compile(
    r"^(?P<subject>.+?)\s+"
    r"(?P<verb>owns|own|maintains|maintain|manages|manage|operates|operate|"
    r"depends\s+on|depend\s+on|requires|require|needs|need|"
    r"lives\s+in|live\s+in|works\s+at|work\s+at|located\s+in|"
    r"hosted\s+in|hosted\s+on|deployed\s+on|deployed\s+in|runs\s+in|run\s+in|"
    r"belongs\s+to|belong\s+to|supports|support|monitors|monitor|"
    r"serves|serve|targets|target|connects\s+to|connect\s+to|"
    r"has|have|is\s+in|is)\s+"
    r"(?P<object>.+?)$",
    re.IGNORECASE,
)

# Pattern D: passive ownership/assignment ("X is owned by Y").
_PASSIVE_SVO_RE = re.compile(
    r"^(?P<subject>.+?)\s+"
    r"(?:is|was|are|were|has\s+been|have\s+been|had\s+been)\s+"
    r"(?P<verb>[a-z]+ed)\s+by\s+(?P<object>.+?)$",
    re.IGNORECASE,
)

# Auxiliary verbs left on the subject by passive/perfect constructions ("API was migrated").
_SUBJECT_AUX_SUFFIX_RE = re.compile(
    r"\s+(?:was|were|is|are|has\s+been|have\s+been|had\s+been|got|been|"
    r"will\s+be|is\s+now|are\s+now|just|recently)$",
    re.IGNORECASE,
)

# Trailing time qualifiers that are not part of the claim value.
_TEMPORAL_SUFFIX_RE = re.compile(
    r"\s+(?:on|at|as\s+of|since|from|by)\s+\d{4}-\d{2}-\d{2}.*$"
    r"|\s+(?:last|this|next)\s+(?:week|month|quarter|year).*$"
    r"|\s+(?:on|in)\s+(?:january|february|march|april|may|june|july|august|"
    r"september|october|november|december)\s+\d{4}.*$",
    re.IGNORECASE,
)

# A second clause glued on with "and" ("X is owned by Y and depends on Z").
_TRAILING_AND_CLAUSE_RE = re.compile(
    r"\s+and\s+(?:also\s+)?"
    r"(?=(?:depends|uses|runs|needs|requires|owns|is|has|supports)\b).+$",
    re.IGNORECASE,
)

# Verbs that map singular/plural base forms into a consistent snake_case verb token.
_VERB_BASE_NORMALIZATION: dict[str, str] = {
    "use": "uses",
    "run": "runs",
    "own": "owns",
    "maintain": "maintains",
    "manage": "manages",
    "operate": "operates",
    "need": "needs",
    "require": "requires",
    "depend_on": "depends_on",
    "import": "imports",
    "install": "installs",
    "live_in": "lives_in",
    "work_at": "works_at",
    "run_in": "runs_in",
    "belong_to": "belongs_to",
    "support": "supports",
    "monitor": "monitors",
    "serve": "serves",
    "target": "targets",
    "connect_to": "connects_to",
    "have": "has",
}


@dataclass
class ExtractionOutcome:
    """Result of claim extraction including provenance of extractor and warnings."""

    claims: list[ExtractedClaim] = field(default_factory=list)
    extractor: str = "llm"
    warnings: list[str] = field(default_factory=list)


def _clean_phrase(value: str) -> str:
    """Trim whitespace/trailing punctuation and strip leading English articles."""
    cleaned = value.strip().rstrip(".!,;:")
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = _LEADING_ARTICLE_RE.sub("", cleaned).strip()
    return cleaned


def _clean_subject(value: str) -> str:
    """Remove passive/perfect auxiliary verbs left on a subject phrase."""
    cleaned = _clean_phrase(value)
    previous = None
    while cleaned and cleaned != previous:
        previous = cleaned
        cleaned = _SUBJECT_AUX_SUFFIX_RE.sub("", cleaned).strip()
    return cleaned


def _clean_object(value: str) -> str:
    """Remove trailing time qualifiers and a second glued-on clause from an object."""
    cleaned = _clean_phrase(value)
    cleaned = _TEMPORAL_SUFFIX_RE.sub("", cleaned).strip().rstrip(".!,;:")
    cleaned = _TRAILING_AND_CLAUSE_RE.sub("", cleaned).strip().rstrip(".!,;:")
    return cleaned


def _build_scope_lookup(settings: Settings) -> dict[str, tuple[str, str]]:
    """Map configured scope keyword -> (dimension, canonical_value) from engine.yaml."""
    scope_cfg = settings.engine.scope_extraction
    lookup: dict[str, tuple[str, str]] = {}
    for dimension, keywords in scope_cfg.dimensions.items():
        for kw in keywords:
            key = kw.strip().lower()
            canonical = scope_cfg.canonical_values.get(key, key)
            lookup[key] = (dimension, canonical)
    return lookup


def _normalize_verb(verb: str) -> str:
    """Convert matched English verb phrase to canonical snake_case."""
    token = re.sub(r"\s+", "_", verb.strip().lower())
    return _VERB_BASE_NORMALIZATION.get(token, token)


def _extract_negation(clause: str) -> tuple[str, bool]:
    """Detect and strip explicit negation markers from a clause."""
    for pattern, replacement in _NEGATION_PATTERNS:
        if pattern.search(clause):
            rewritten = pattern.sub(replacement, clause, count=1)
            rewritten = re.sub(r"\s+", " ", rewritten).strip()
            return rewritten, True
    return clause, False


def _extract_scope_from_clause(
    clause: str, scope_lookup: dict[str, tuple[str, str]]
) -> tuple[str, dict[str, str]]:
    """Extract leading or trailing configured scope tags from a clause."""
    extracted_scope: dict[str, str] = {}
    working = clause.strip()

    lead_match = _LEADING_SCOPE_RE.match(working)
    if lead_match:
        token = lead_match.group(1).strip().lower()
        if token in scope_lookup:
            dim, canonical = scope_lookup[token]
            extracted_scope[dim] = canonical
            working = lead_match.group(2).strip()

    trail_match = _TRAILING_SCOPE_RE.match(working)
    if trail_match:
        token = trail_match.group(2).strip().lower()
        if token in scope_lookup:
            dim, canonical = scope_lookup[token]
            extracted_scope[dim] = canonical
            working = trail_match.group(1).strip()

    return working, extracted_scope


def _parse_single_sentence(
    sentence: str,
    base_context: dict[str, str],
    settings: Settings,
    known_predicates: set[str],
    scope_lookup: dict[str, tuple[str, str]],
) -> ExtractedClaim | None:
    """Parse one declarative English sentence into an ExtractedClaim or return None."""
    working = sentence.strip()
    if not working or working.endswith("?"):
        return None
    working = working.rstrip(".!").strip()
    if not working:
        return None

    # 1. Strip optional trailing dependency clause ("which depends on ...").
    depends_on_text: str | None = None
    dep_match = _DEPENDS_CLAUSE_RE.search(working)
    if dep_match:
        depends_on_text = _clean_phrase(dep_match.group(1))
        working = working[: dep_match.start()].strip()

    # 2. Extract leading/trailing scope qualifiers.
    working, inline_scope = _extract_scope_from_clause(working, scope_lookup)

    # 3. Detect explicit negation.
    working, negation = _extract_negation(working)

    subject = ""
    predicate = ""
    obj = ""

    # 4. Match generic SVO grammar patterns in specificity order.
    pkg_match = _PACKAGE_SVO_RE.match(working)
    if pkg_match:
        subject = _clean_subject(pkg_match.group("subject"))
        verb_tok = _normalize_verb(pkg_match.group("verb"))
        predicate = f"{verb_tok}_package"
        obj = _clean_object(pkg_match.group("object"))
    else:
        adopt_match = _ADOPTION_SVO_RE.match(working)
        if adopt_match:
            subject = _clean_subject(adopt_match.group("subject"))
            raw_obj = _clean_object(adopt_match.group("object"))
            ver_match = _VERSION_OBJECT_RE.match(raw_obj)
            if ver_match:
                tool = ver_match.group("tool").strip().lower()
                predicate = f"{tool}_version"
                obj = ver_match.group("version").strip()
            else:
                predicate = _normalize_verb(adopt_match.group("verb"))
                obj = raw_obj
        else:
            passive_match = _PASSIVE_SVO_RE.match(working)
            if passive_match:
                subject = _clean_subject(passive_match.group("subject"))
                predicate = _normalize_verb(passive_match.group("verb") + "_by")
                obj = _clean_object(passive_match.group("object"))
            else:
                gen_match = _GENERAL_SVO_RE.match(working)
                if gen_match:
                    subject = _clean_subject(gen_match.group("subject"))
                    verb_tok = _normalize_verb(gen_match.group("verb"))
                    raw_obj = _clean_object(gen_match.group("object"))
                    # Handle "<subject> has/is_in <known_predicate> <value>" generically.
                    parts = raw_obj.split(" ", 1)
                    if (
                        verb_tok in ("has", "is_in")
                        and len(parts) == 2
                        and parts[0].lower() in known_predicates
                    ):
                        predicate = parts[0].lower()
                        obj = _clean_object(parts[1])
                    else:
                        predicate = verb_tok
                        obj = raw_obj

    if not subject or not predicate or not obj:
        return None

    # 5. If grammatical subject is itself a configured scope keyword, lift it into scope.
    merged_scope: dict[str, str] = {}
    merged_scope.update(inline_scope)
    subj_key = subject.lower()
    if subj_key in scope_lookup:
        dim, canonical = scope_lookup[subj_key]
        merged_scope[dim] = canonical
        subject = settings.engine.scope_extraction.default_scoped_subject

    # Caller-provided context merges with extracted scope (explicit caller tags win).
    for k, v in base_context.items():
        key_clean = k.strip().lower()
        val_clean = v.strip().lower()
        val_clean = settings.engine.scope_extraction.canonical_values.get(
            val_clean, val_clean
        )
        if key_clean and val_clean:
            merged_scope[key_clean] = val_clean

    return ExtractedClaim(
        subject=subject,
        predicate=predicate,
        object=obj,
        scope=merged_scope,
        valid_from=None,
        negation=negation,
        certainty=settings.scoring.fallback_certainty,
        depends_on_text=depends_on_text,
    )


def fallback_extract_claims(
    text: str,
    context: dict[str, str] | None,
    settings: Settings,
    known_predicates: set[str] | None = None,
) -> ExtractionOutcome:
    """Generic, domain-agnostic SVO fallback extractor when no LLM is available."""
    base_context = context or {}
    pred_set = {p.strip().lower() for p in (known_predicates or set())}
    scope_lookup = _build_scope_lookup(settings)

    raw_sentences = [
        chunk.strip() for chunk in _SENTENCE_SPLIT_RE.split(text.strip()) if chunk.strip()
    ]
    claims: list[ExtractedClaim] = []
    for sentence in raw_sentences:
        parsed = _parse_single_sentence(
            sentence,
            base_context=base_context,
            settings=settings,
            known_predicates=pred_set,
            scope_lookup=scope_lookup,
        )
        if parsed is not None:
            claims.append(parsed)

    warnings: list[str] = []
    if not claims:
        warnings.append(
            "Fallback extractor could not parse a structured claim from the input text."
        )
    return ExtractionOutcome(claims=claims, extractor="fallback", warnings=warnings)


def extract_claims(
    text: str,
    context: dict[str, str] | None,
    llm: LLMProvider,
    settings: Settings,
    known_predicates: list[str] | None = None,
) -> ExtractionOutcome:
    """Extract structured claims via cached LLM with fallback when unavailable or invalid."""
    base_context = context or {}
    predicate_list = sorted(set(known_predicates or []))

    prompt = render_prompt(
        settings.prompts_dir,
        EXTRACT_PROMPT_FILE,
        known_predicates=", ".join(predicate_list) if predicate_list else "(none)",
        context_json=json.dumps(base_context, sort_keys=True),
        default_scoped_subject=settings.engine.scope_extraction.default_scoped_subject,
        text=text,
    )

    try:
        response = llm.complete_json(prompt, ExtractionResponse)
        merged_claims: list[ExtractedClaim] = []
        for claim in response.claims:
            merged_scope = {
                k.strip().lower(): settings.engine.scope_extraction.canonical_values.get(
                    v.strip().lower(), v.strip().lower()
                )
                for k, v in claim.scope.items()
                if k.strip() and v.strip()
            }
            for k, v in base_context.items():
                key_clean = k.strip().lower()
                val_clean = settings.engine.scope_extraction.canonical_values.get(
                    v.strip().lower(), v.strip().lower()
                )
                if key_clean and val_clean:
                    merged_scope[key_clean] = val_clean
            merged_claims.append(claim.model_copy(update={"scope": merged_scope}))

        warnings: list[str] = []
        if not merged_claims:
            warnings.append("LLM extractor found no factual claims in the input text.")
        return ExtractionOutcome(claims=merged_claims, extractor="llm", warnings=warnings)
    except LLMError as exc:
        outcome = fallback_extract_claims(
            text=text,
            context=base_context,
            settings=settings,
            known_predicates=set(predicate_list),
        )
        if llm.provider_name != "none":
            outcome.warnings.insert(
                0,
                f"LLM extraction failed ({exc}); used generic fallback extractor.",
            )
        return outcome
