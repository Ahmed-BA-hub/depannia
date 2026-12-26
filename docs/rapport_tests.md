# Rapport de tests (séance 6)

Le 26/12/2026, sur le PC de démo : **50 tests réussis sur 50 en 0,37 s** (limite du cours : 3 s) et **97 % de couverture** (minimum : 80 %). Aucun appel réseau et aucun modèle chargé : Qdrant, le reranker, Ollama et PostgreSQL sont remplacés par des doublures (`tests/conftest.py`).

## `pytest -v`

```text
================================================ test session starts =================================================
platform win32 -- Python 3.12.3
cachedir: .pytest_cache
rootdir: Projet_Federateur_DepannIA
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0, langsmith-0.16.2, asyncio-1.5.0, cov-7.1.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collecting ... collected 50 items

tests/test_api_endpoints.py::test_chat_stream_protocol PASSED                                                   [  2%]
tests/test_api_endpoints.py::test_session_id_is_kept PASSED                                                     [  4%]
tests/test_api_endpoints.py::test_a_follow_up_uses_the_conversation PASSED                                      [  6%]
tests/test_api_endpoints.py::test_unreadable_conversation_does_not_block_the_answer PASSED                      [  8%]
tests/test_api_endpoints.py::test_answer_is_saved PASSED                                                        [ 10%]
tests/test_api_endpoints.py::test_failed_save_does_not_lose_the_answer PASSED                                   [ 12%]
tests/test_api_endpoints.py::test_feedback_is_saved PASSED                                                      [ 14%]
tests/test_api_endpoints.py::test_feedback_on_an_unknown_answer_gives_404 PASSED                                [ 16%]
tests/test_api_endpoints.py::test_failure_midway_ends_with_an_error_event PASSED                                [ 18%]
tests/test_api_endpoints.py::test_health_ok PASSED                                                              [ 20%]
tests/test_api_endpoints.py::test_health_degraded_gives_503 PASSED                                              [ 22%]
tests/test_api_endpoints.py::test_unexpected_error_gives_a_clean_500 PASSED                                     [ 24%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[empty] PASSED                                             [ 26%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[spaces] PASSED                                            [ 28%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[too short] PASSED                                         [ 30%]
tests/test_rag_pipeline.py::test_bad_prompt_gives_422[too long] PASSED                                          [ 32%]
tests/test_rag_pipeline.py::test_refused_field_gives_422[top_k] PASSED                                          [ 34%]
tests/test_rag_pipeline.py::test_refused_field_gives_422[session_id not a UUID] PASSED                          [ 36%]
tests/test_rag_pipeline.py::test_prompt_length_limits PASSED                                                    [ 38%]
tests/test_rag_pipeline.py::test_rrf_formula PASSED                                                             [ 40%]
tests/test_rag_pipeline.py::test_search_is_limited_to_the_model_named PASSED                                    [ 42%]
tests/test_rag_pipeline.py::test_reranker_changes_the_order PASSED                                              [ 44%]
tests/test_rag_pipeline.py::test_normal_answer PASSED                                                           [ 46%]
tests/test_rag_pipeline.py::test_only_the_excerpts_numbers_are_cited PASSED                                     [ 48%]
tests/test_rag_pipeline.py::test_a_missing_piece_is_asked_for[no brand] PASSED                                  [ 50%]
tests/test_rag_pipeline.py::test_a_missing_piece_is_asked_for[brand only] PASSED                                [ 52%]
tests/test_rag_pipeline.py::test_a_missing_piece_is_asked_for[no such manual] PASSED                            [ 54%]
tests/test_rag_pipeline.py::test_a_missing_piece_is_asked_for[code only] PASSED                                 [ 56%]
tests/test_rag_pipeline.py::test_a_missing_piece_is_asked_for[what it covers] PASSED                            [ 58%]
tests/test_rag_pipeline.py::test_a_missing_piece_is_asked_for[model only] PASSED                                [ 60%]
tests/test_rag_pipeline.py::test_topic_missing_from_the_manual_asks_back PASSED                                 [ 62%]
tests/test_rag_pipeline.py::test_unknown_error_code_lists_the_known_ones PASSED                                 [ 64%]
tests/test_rag_pipeline.py::test_low_reranker_score_refuses PASSED                                              [ 66%]
tests/test_rag_pipeline.py::test_known_error_code_is_answered_despite_a_low_score PASSED                        [ 68%]
tests/test_rag_pipeline.py::test_leaving_early_stops_gemma PASSED                                               [ 70%]
tests/test_rag_pipeline.py::test_the_conversation_gives_what_is_missing[model kept] PASSED                      [ 72%]
tests/test_rag_pipeline.py::test_the_conversation_gives_what_is_missing[problem kept] PASSED                    [ 74%]
tests/test_rag_pipeline.py::test_the_conversation_gives_what_is_missing[another of our brands] PASSED           [ 76%]
tests/test_rag_pipeline.py::test_the_conversation_gives_what_is_missing[another brand] PASSED                   [ 78%]
tests/test_rag_pipeline.py::test_the_conversation_gives_what_is_missing[brand not told] PASSED                  [ 80%]
tests/test_rag_pipeline.py::test_the_conversation_gives_what_is_missing[another appliance since] PASSED         [ 82%]
tests/test_rag_pipeline.py::test_a_general_question_searches_every_manual_of_its_type PASSED                    [ 84%]
tests/test_rag_pipeline.py::test_what_no_manual_covers_gets_a_short_reply_without_source[Who are you?] PASSED   [ 86%]
tests/test_rag_pipeline.py::test_what_no_manual_covers_gets_a_short_reply_without_source[Which oven is the best?] PASSED [ 88%]
tests/test_rag_pipeline.py::test_what_no_manual_covers_gets_a_short_reply_without_source[My Siemens is leaking] PASSED [ 90%]
tests/test_rag_pipeline.py::test_the_short_reply_knows_the_conversation PASSED                                  [ 92%]
tests/test_rag_pipeline.py::test_a_follow_up_is_completed_only_if_nothing_is_found PASSED                       [ 94%]
tests/test_rag_pipeline.py::test_it_never_means_another_appliance PASSED                                        [ 96%]
tests/test_rag_pipeline.py::test_other_manuals_can_answer_a_general_question PASSED                             [ 98%]
tests/test_rag_pipeline.py::test_gemma_cannot_invent_a_brand PASSED                                             [100%]

================================================= 50 passed in 0.37s =================================================
```

## `pytest --cov=app --cov-report=term-missing --cov-fail-under=80`

```text
Name                           Stmts   Miss  Cover   Missing
------------------------------------------------------------
app\__init__.py                    0      0   100%
app\api\__init__.py                0      0   100%
app\api\routes.py                 69      2    97%   115-116
app\core\__init__.py               0      0   100%
app\core\appliances.py            84      0   100%
app\core\config.py                 6      0   100%
app\core\database.py              10      2    80%   21-22
app\main.py                       33      8    76%   28-44
app\models\__init__.py             0      0   100%
app\models\chat.py                24      0   100%
app\schemas\__init__.py            0      0   100%
app\schemas\chat.py               30      0   100%
app\schemas\health.py             10      0   100%
app\services\__init__.py           0      0   100%
app\services\conversation.py      49      1    98%   110
app\services\history.py           29      0   100%
app\services\rag_engine.py       173      1    99%   139
------------------------------------------------------------
TOTAL                            517     14    97%
Required test coverage of 80% reached. Total coverage: 97.29%
================================================= 50 passed in 0.71s =================================================
```

Ce qui n'est pas couvert, et pourquoi : le démarrage réel de l'API (`app/main.py`, qui charge les vrais modèles) et l'ouverture d'une vraie session PostgreSQL (`app/core/database.py`), vérifiés en lançant l'application (`/health`) ; le client qui part en pleine réponse (`app/api/routes.py`), vérifié avec le bouton Stop, car le client de test attend toujours la réponse complète ; une recherche sans aucun résultat (`app/services/rag_engine.py`) ; « how do I clean it? » posé en premier, sans conversation pour compléter la question (`app/services/conversation.py`).

## Qualité du code

```text
> ruff check .
All checks passed!

> ruff format --check .
31 files already formatted

> mypy app --ignore-missing-imports
Success: no issues found in 17 source files
```
