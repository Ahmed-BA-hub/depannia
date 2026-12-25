# Rapport de tests (séance 6)

Le 25/12/2026, sur le PC de démo : **30 tests réussis sur 30 en 0,25 s** (limite du cours : 3 s) et **97 % de couverture** (minimum : 80 %). Aucun appel réseau et aucun modèle chargé : Qdrant, le reranker, Ollama et PostgreSQL sont remplacés par des doublures (`tests/conftest.py`).

## `pytest -v`

```text
================================================= test session starts =================================================
platform win32 -- Python 3.12.3
cachedir: .pytest_cache
rootdir: Projet_Federateur_DepannIA
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0, langsmith-0.16.2, asyncio-1.5.0, cov-7.1.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collecting ... collected 30 items

tests/test_api_endpoints.py::test_chat_stream_protocol PASSED                                                    [  3%]
tests/test_api_endpoints.py::test_session_id_is_kept PASSED                                                      [  6%]
tests/test_api_endpoints.py::test_answer_is_saved PASSED                                                         [ 10%]
tests/test_api_endpoints.py::test_failed_save_does_not_lose_the_answer PASSED                                    [ 13%]
tests/test_api_endpoints.py::test_feedback_is_saved PASSED                                                       [ 16%]
tests/test_api_endpoints.py::test_feedback_on_an_unknown_answer_gives_404 PASSED                                 [ 20%]
tests/test_api_endpoints.py::test_failure_midway_ends_with_an_error_event PASSED                                 [ 23%]
tests/test_api_endpoints.py::test_health_ok PASSED                                                               [ 26%]
tests/test_api_endpoints.py::test_health_degraded_gives_503 PASSED                                               [ 30%]
tests/test_api_endpoints.py::test_unexpected_error_gives_a_clean_500 PASSED                                      [ 33%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[empty] PASSED                                              [ 36%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[spaces] PASSED                                             [ 40%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[too short] PASSED                                          [ 43%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[too long] PASSED                                           [ 46%]
tests/test_rag_pipeline.py::test_refused_field_gives_422[top_k] PASSED                                           [ 50%]
tests/test_rag_pipeline.py::test_refused_field_gives_422[session_id not a UUID] PASSED                           [ 53%]
tests/test_rag_pipeline.py::test_prompt_length_limits PASSED                                                     [ 56%]
tests/test_rag_pipeline.py::test_rrf_formula PASSED                                                              [ 60%]
tests/test_rag_pipeline.py::test_search_is_limited_to_the_model_named PASSED                                     [ 63%]
tests/test_rag_pipeline.py::test_reranker_changes_the_order PASSED                                               [ 66%]
tests/test_rag_pipeline.py::test_normal_answer PASSED                                                            [ 70%]
tests/test_rag_pipeline.py::test_only_the_excerpts_numbers_are_cited PASSED                                      [ 73%]
tests/test_rag_pipeline.py::test_no_model_named_asks_for_it[no brand] PASSED                                     [ 76%]
tests/test_rag_pipeline.py::test_no_model_named_asks_for_it[brand only] PASSED                                   [ 80%]
tests/test_rag_pipeline.py::test_no_model_named_asks_for_it[no such manual] PASSED                               [ 83%]
tests/test_rag_pipeline.py::test_topic_missing_from_the_manual_asks_back PASSED                                  [ 86%]
tests/test_rag_pipeline.py::test_unknown_error_code_lists_the_known_ones PASSED                                  [ 90%]
tests/test_rag_pipeline.py::test_low_reranker_score_refuses PASSED                                               [ 93%]
tests/test_rag_pipeline.py::test_known_error_code_is_answered_despite_a_low_score PASSED                         [ 96%]
tests/test_rag_pipeline.py::test_leaving_early_stops_gemma PASSED                                                [100%]

================================================= 30 passed in 0.25s ==================================================
```

## `pytest --cov=app --cov-report=term-missing --cov-fail-under=80`

```text
Name                         Stmts   Miss  Cover   Missing
----------------------------------------------------------
app\__init__.py                  0      0   100%
app\api\__init__.py              0      0   100%
app\api\routes.py               68      2    97%   114-115
app\core\__init__.py             0      0   100%
app\core\appliances.py          40      0   100%
app\core\config.py               6      0   100%
app\core\database.py            10      2    80%   21-22
app\main.py                     33      8    76%   28-44
app\models\__init__.py           0      0   100%
app\models\chat.py              24      0   100%
app\schemas\__init__.py          0      0   100%
app\schemas\chat.py             30      0   100%
app\schemas\health.py           10      0   100%
app\services\__init__.py         0      0   100%
app\services\history.py         17      0   100%
app\services\rag_engine.py     151      1    99%   128
----------------------------------------------------------
TOTAL                          389     13    97%
Required test coverage of 80% reached. Total coverage: 96.66%
================================================= 30 passed in 0.48s ==================================================
```

Ce qui n'est pas couvert, et pourquoi : le démarrage réel de l'API (`app/main.py`, qui charge les vrais modèles) et l'ouverture d'une vraie session PostgreSQL (`app/core/database.py`), vérifiés en lançant l'application (`/health`) ; le client qui part en pleine réponse (`app/api/routes.py`), vérifié avec le bouton Stop, car le client de test attend toujours la réponse complète ; une recherche sans aucun résultat (`app/services/rag_engine.py`).

## Qualité du code

```text
> ruff check .
All checks passed!

> ruff format --check .
30 files already formatted

> mypy app --ignore-missing-imports
Success: no issues found in 16 source files
```
