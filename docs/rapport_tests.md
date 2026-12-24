# Rapport de tests (séance 6)

Le 24/12/2026, sur le PC de démo : **26 tests réussis sur 26 en 0,19 s** (limite du cours : 3 s) et **97 % de couverture** (minimum : 80 %). Aucun appel réseau et aucun modèle chargé : Qdrant, le reranker, Ollama et PostgreSQL sont remplacés par des doublures (`tests/conftest.py`).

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
collecting ... collected 26 items

tests/test_api_endpoints.py::test_chat_stream_protocol PASSED                                                    [  3%]
tests/test_api_endpoints.py::test_session_id_is_kept PASSED                                                      [  7%]
tests/test_api_endpoints.py::test_answer_is_saved PASSED                                                         [ 11%]
tests/test_api_endpoints.py::test_failed_save_does_not_lose_the_answer PASSED                                    [ 15%]
tests/test_api_endpoints.py::test_failure_midway_ends_with_an_error_event PASSED                                 [ 19%]
tests/test_api_endpoints.py::test_health_ok PASSED                                                               [ 23%]
tests/test_api_endpoints.py::test_health_degraded_gives_503 PASSED                                               [ 26%]
tests/test_api_endpoints.py::test_unexpected_error_gives_a_clean_500 PASSED                                      [ 30%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[empty] PASSED                                              [ 34%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[spaces] PASSED                                             [ 38%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[too short] PASSED                                          [ 42%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[too long] PASSED                                           [ 46%]
tests/test_rag_pipeline.py::test_refused_field_gives_422[top_k] PASSED                                           [ 50%]
tests/test_rag_pipeline.py::test_refused_field_gives_422[session_id not a UUID] PASSED                           [ 53%]
tests/test_rag_pipeline.py::test_prompt_length_limits PASSED                                                     [ 57%]
tests/test_rag_pipeline.py::test_rrf_formula PASSED                                                              [ 61%]
tests/test_rag_pipeline.py::test_search_is_limited_to_the_model_named PASSED                                     [ 65%]
tests/test_rag_pipeline.py::test_reranker_changes_the_order PASSED                                               [ 69%]
tests/test_rag_pipeline.py::test_normal_answer PASSED                                                            [ 73%]
tests/test_rag_pipeline.py::test_no_model_named_asks_for_it[no brand] PASSED                                     [ 76%]
tests/test_rag_pipeline.py::test_no_model_named_asks_for_it[brand only] PASSED                                   [ 80%]
tests/test_rag_pipeline.py::test_no_model_named_asks_for_it[no such manual] PASSED                               [ 84%]
tests/test_rag_pipeline.py::test_topic_missing_from_the_manual_asks_back PASSED                                  [ 88%]
tests/test_rag_pipeline.py::test_unknown_error_code_lists_the_known_ones PASSED                                  [ 92%]
tests/test_rag_pipeline.py::test_low_reranker_score_refuses PASSED                                               [ 96%]
tests/test_rag_pipeline.py::test_leaving_early_stops_gemma PASSED                                                [100%]

================================================= 26 passed in 0.19s ==================================================
```

## `pytest --cov=app --cov-report=term-missing --cov-fail-under=80`

```text
Name                         Stmts   Miss  Cover   Missing
----------------------------------------------------------
app\__init__.py                  0      0   100%
app\api\__init__.py              0      0   100%
app\api\routes.py               64      2    97%   108-109
app\core\__init__.py             0      0   100%
app\core\appliances.py          40      0   100%
app\core\config.py               6      0   100%
app\core\database.py            10      2    80%   21-22
app\main.py                     31      7    77%   27-41
app\models\__init__.py           0      0   100%
app\models\chat.py              20      0   100%
app\schemas\__init__.py          0      0   100%
app\schemas\chat.py             25      0   100%
app\schemas\health.py           10      0   100%
app\services\__init__.py         0      0   100%
app\services\history.py          9      0   100%
app\services\rag_engine.py     143      1    99%   126
----------------------------------------------------------
TOTAL                          358     12    97%
Required test coverage of 80% reached. Total coverage: 96.65%
================================================= 26 passed in 0.39s ==================================================
```

Ce qui n'est pas couvert, et pourquoi : le démarrage réel de l'API (`app/main.py`, qui charge les vrais modèles), l'ouverture d'une vraie session PostgreSQL (`app/core/database.py`) et quelques lignes de cas rares. Les tests n'y passent pas exprès : ils devraient alors lancer Ollama et PostgreSQL. Ces lignes sont vérifiées en lançant l'application (`/health`).

## Qualité du code

```text
> ruff check .
All checks passed!

> ruff format --check .
30 files already formatted

> mypy app --ignore-missing-imports
Success: no issues found in 16 source files
```
