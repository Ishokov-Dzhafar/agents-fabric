# План интерактивного CLI codefab

CF-00–CF-03 завершены, [контракт и разрешения CF-03](cf-03.md) согласованы человеком 2026-12-30. Работа ведётся в интеграционной ветке `feature/codefab-cli`, следующая карточка — CF-04. Основание — [спецификация](../../interactive-cli-spec.md). Продуктовые Story остаются открытыми до реализации и проверки.

## Цель и границы

Пользователь запускает `codefab`, выбирает проект и тред, управляет работой slash-командами, видит недавнее продвижение и меняет модель с effort. Существующий `python -m orchestrator` сохраняет роль неинтерактивного интерфейса автоматизации.

На актуальном main workflow в `application/graph.py` использует SQLite checkpoints, `RunProfile` и `RoleSettings`. Отдельная команда `diagnose` использует собственный `AgentRunner`, `ClaudeStepAdapter` и usage journal. По решению CF-00 первая версия охватывает workflow-треды, diagnose сохраняет существующий неинтерактивный контракт.

## Spec-driven development

1. Требование сначала получает EC в согласованной спецификации и связь с карточкой и публичным наблюдением в матрице.
2. Перед изменением кода исполнитель проверяет описание поведения, зависимости, соглашения и seam своей карточки.
3. Новый обнаруженный контракт сначала согласуется в спецификации. Тест не становится самостоятельным источником новых требований.
4. Завершение карточки требует доказательства результата, обратной связи с EC и обновления затронутой документации. План и чек-лист различают намерение и выполненную работу.

## Test-driven development

Story выполняется вертикальными циклами. Сначала один тест через согласованную публичную границу. Записать RED по ожидаемой причине. Затем минимальная реализация и GREEN. После этого локальная проверка структуры при зелёных тестах, следующий сценарий и повтор цикла. Исследования и согласования завершаются артефактами без искусственных падающих тестов.

Тесты наблюдают экран, результат команды, профиль fake-вызова и следующий доступный gate. Проверки приватных методов и формы внутренних SQL-таблиц не заменяют пользовательский контракт. Если сценарий уже проходит, его GREEN фиксируется как регрессия. Специально ломать реализацию ради RED запрещено.

## Публичные границы, согласованные в CF-00

| Граница | Наблюдаемый результат | Контролируемая внешняя сторона |
|---|---|---|
| Установленный `codefab` через управляемый TTY | Экран, приглашение, навигация, slash-команда, exit code | Ввод клавиш, размер терминала, fake execution ports |
| Существующий `orchestrator.__main__.main` | JSON, exit code, следующий gate | Fake ports и временное хранилище |
| Согласованный query/command интерфейс управления запуском | Карточка, версия, принятие или конфликт, восстановление | Временное SQLite-хранилище, часы и барьеры |
| `AgentPort.run_agent` на границе адаптера | Фактически выбранные настройки и результат вызова | Fake subprocess/transport, существующие offline guards |

Новые query/command имена и сигнатуры появятся в CF-02 и будут подтверждены в CF-03. Согласование seams необходимо до написания соответствующих тестов.

## Решения и gates

| Вопрос | Предложение | Кто подтверждает | Блокирует |
|---|---|---|---|
| Область model/effort | Общий профиль workflow-треда, diagnose сохраняет существующий контракт | Согласовано человеком в CF-00 2026-12-30 | Продуктовый gate закрыт |
| Граница переключения | Следующий агентский вызов, технические детали границы определяются в CF-02 | Контракт утверждён в CF-03 2026-12-30 | CF-20–CF-24, gate согласования закрыт |
| Ожидание человека | Изменение профиля сохраняет gate, продолжение отдельной командой | Согласовано человеком в CF-00 2026-12-30 | Продуктовый gate закрыт |
| Исполнитель и выход | Отдельный процесс, thread/checkout locks и выход с ожиданием безопасной паузы | Контракт утверждён в CF-03 2026-12-30 | CF-18–CF-25 |
| Каталог моделей, effort и квалификация | Проверенные возможности и существующие policy/admission | CF-01/CF-03 завершены, квалификация профиля проверяется перед вызовом | CF-12–CF-17 |
| Терминальная библиотека | prompt_toolkit==3.0.53, проверен и разрешён в CF-03 | Контракт утверждён в CF-03 2026-12-30 | CF-04–CF-05 |
| Новая зависимость или окружение | Отдельное разрешение по правилам проекта | Человек | Только затронутые действия |

## Форма данных и reuse

Результат CF-01 от 2026-12-30 — [проверенные возможности моделей и границы допуска](capabilities.md). Контракт их использования утверждён в CF-03.

CF-02 подготовила [контракт состояния и управления](execution-contract.md), утверждённый человеком в CF-03 до реализации. Он должен представить устойчивую идентичность проекта, последнее состояние треда, осмысленное updated_at, версию управления, действующий и ожидающий профиль и фактический профиль вызова. `RunProfile.roles` и `RoleSettings` используются повторно. Диагностические логи не становятся пользовательской историей.

`SqliteSaver` остаётся основанием workflow checkpoints. Отдельная проекция вводится только при подтверждённой необходимости и с восстановлением из авторитетных записей. Интерфейсы не записывают конкурентно в активное graph state. Способ сериализации, транзакции и восстановления должен пройти CF-02/CF-03, прежде чем задачи закрепят имена новых модулей.

## Порядок небольших шагов

| Задача | Результат | Тип | Зависимости |
|---|---|---|---|
| [CF-00](cf-00.md) | Согласовать поведение и границы тестирования | человек | — |
| [CF-01](cf-01.md) | Проверить возможности моделей и effort | исследование | CF-00 |
| [CF-02](cf-02.md) | Спроектировать минимальный контракт исполнения | исследование | CF-00, CF-01 |
| [CF-03](cf-03.md) | Утвердить контракт и необходимые зависимости | человек | CF-02 |
| [CF-04](cf-04.md) | Открывать консоль командой codefab | Story | CF-03 |
| [CF-05](cf-05.md) | Вводить slash-команды с подсказками | Story | CF-04 |
| [CF-06](cf-06.md) | Читать список сохранённых запусков | Story | CF-05 |
| [CF-07](cf-07.md) | Фиксировать время продвижения треда | Story | CF-06 |
| [CF-08](cf-08.md) | Фильтровать историю по проекту | Story | CF-06, CF-07 |
| [CF-09](cf-09.md) | Показывать карточку выбранного треда | Story | CF-06, CF-08 |
| [CF-18](cf-18.md) | Сериализовать исполнение одного треда | Story | CF-02, CF-03, CF-09 |
| [CF-10](cf-10.md) | Продолжать тред из контекстного меню | Story | CF-09, CF-18 |
| [CF-11](cf-11.md) | Запускать retrieval внутри консоли | Story | CF-05 |
| [CF-12](cf-12.md) | Показывать допустимые модели и effort | Story | CF-01, CF-03, CF-05 |
| [CF-13](cf-13.md) | Закреплять параметры исполнения в треде | Story | CF-12 |
| [CF-14](cf-14.md) | Передавать явные параметры Claude | Story | CF-13 |
| [CF-15](cf-15.md) | Передавать явные параметры Codex | Story | CF-13 |
| [CF-16](cf-16.md) | Создавать запуск через мастер | Story | CF-10, CF-12, CF-13, CF-14, CF-15 |
| [CF-17](cf-17.md) | Менять профиль ожидающего треда | Story | CF-09, CF-12, CF-13, CF-14, CF-15, CF-18 |
| [CF-19](cf-19.md) | Оставлять консоль доступной при исполнении | Story | CF-18, CF-05, CF-09 |
| [CF-20](cf-20.md) | Сохранять ожидающее переключение профиля | Story | CF-17, CF-18, CF-19 |
| [CF-21](cf-21.md) | Применять профиль на границе вызова | Story | CF-20, CF-14, CF-15 |
| [CF-22](cf-22.md) | Отменять ожидающую смену с проверкой версии | Story | CF-20, CF-21 |
| [CF-23](cf-23.md) | Сохранять фактический профиль вызовов | Story | CF-21 |
| [CF-24](cf-24.md) | Восстанавливать управление после сбоя | Story | CF-18, CF-21, CF-23 |
| [CF-25](cf-25.md) | Выходить из консоли с активным запуском | Story | CF-19, CF-24 |
| [CF-26](cf-26.md) | Сохранять безопасный терминальный ввод | Story | CF-05, CF-19 |
| [CF-27](cf-27.md) | Проверить старые треды и интерфейсы | Story | CF-10, CF-13, CF-17, CF-24 |
| [CF-28](cf-28.md) | Подтвердить сквозные сценарии codefab | Story | CF-11, CF-16, CF-22, CF-23, CF-25, CF-26, CF-27 |

Порядок таблицы учитывает зависимости, CF-18 намеренно выполняется перед CF-10 и CF-17. Номер карточки является устойчивым ID и не задаёт порядок выполнения.

Чек-лист исполнения находится в [todo.md](todo.md). Каждая [карточка](README.md) содержит собственные критерии, сценарии, область файлов и проверку. Ориентир Story — 1–2 часа после утверждения контрактов и не более пяти production/test файлов. При превышении карточка делится до RED. Синхронизация затронутой документации обязательна в том же изменении и не скрывается внутри оценки кода.

## Контрольные точки

- После CF-00–CF-03 подтверждены продуктовые решения, seams, технические контракты и необходимые разрешения. До этого реализация заблокирована.
- После CF-04–CF-06 установленный codefab открывается, принимает команды и читает сохранённые треды. Публичные тесты и Docker make check зелёные.
- После CF-07–CF-09 история сортируется и фильтруется. Затем CF-18 подтверждает единственного владельца и версии, после него CF-10 открывает безопасное продолжение через UI.
- После CF-11–CF-13 retrieval доступен, варианты моделей проверены, параметры треда закрепляются независимо от env.
- После CF-14–CF-17 адаптеры получают явные параметры, новый и ожидающий запуск управляются через UI. Требуемая квалификация проверяется отдельно.
- После ранее выполненного CF-18 задачи CF-19–CF-20 сохраняют доступность UI и ожидающую смену. CF-10 и CF-17 используют уже действующую сериализацию.
- После CF-21–CF-23 смена применяется на границе вызова, конфликты различаются, исторические параметры достоверны.
- После CF-24–CF-26 восстановление, выход и терминальный ввод проходят сбойные и TTY-сценарии.
- После CF-27–CF-28 доказаны legacy-совместимость и все EC. Непройденный gate или проверка остаётся явным ограничением.

## Матрица трассировки

| Критерий спецификации | Карточки | Статус | Проверки | Что не покрыто и оговорки |
|---|---|---|---|---|
| EC-01 | [CF-00](cf-00.md), [CF-03](cf-03.md), [CF-04](cf-04.md), [CF-27](cf-27.md), [CF-28](cf-28.md) | Покрыт | [`test_installed_codefab_opens_console_and_quits`](../../../tests/test_codefab_entrypoint.py)<br>[`test_installed_codefab_prints_help_without_a_terminal`](../../../tests/test_codefab_entrypoint.py)<br>[`test_status_of_the_command_line_prints_the_json_of_main`](../../../tests/test_codefab_legacy.py)<br>[`test_wrong_arguments_print_usage_and_exit_2`](../../../tests/test_codefab_legacy.py)<br>[`test_the_mcp_server_speaks_only_json_rpc_on_stdio`](../../../tests/test_codefab_legacy.py)<br>[`test_diagnose_entrypoint_runs_fake_claude_search_read_check_then_stops_at_proposal`](../../../tests/test_agent_diagnostic_cli.py) | — |
| EC-02 | [CF-05](cf-05.md), [CF-10](cf-10.md), [CF-11](cf-11.md), [CF-16](cf-16.md), [CF-28](cf-28.md) | Покрыт | [`test_slash_shows_commands_with_descriptions`](../../../tests/test_codefab_terminal.py)<br>[`test_tab_completes_a_command`](../../../tests/test_codefab_terminal.py)<br>[`test_arrows_and_enter_select_a_command`](../../../tests/test_codefab_terminal.py)<br>[`test_escape_cancels_the_input_without_running_it`](../../../tests/test_codefab_terminal.py)<br>[`test_history_recalls_a_command_without_running_it`](../../../tests/test_codefab_terminal.py)<br>[`test_start_runs_to_the_first_gate_and_shows_the_new_card`](../../../tests/test_codefab_start.py)<br>[`test_resume_accept_moves_the_selected_thread_to_the_next_gate`](../../../tests/test_codefab_resume.py)<br>[`test_retry_repeats_the_unfinished_step`](../../../tests/test_codefab_resume.py)<br>[`test_status_keeps_the_selected_thread_and_reads_its_state_again`](../../../tests/test_codefab_thread_card.py)<br>[`test_search_shows_the_chunks_and_leaves_the_runs_as_they_were`](../../../tests/test_codefab_retrieval.py)<br>[`test_the_way_from_a_start_to_a_recovered_run`](../../../tests/test_codefab_acceptance.py) | — |
| EC-03 | [CF-06](cf-06.md), [CF-08](cf-08.md), [CF-28](cf-28.md) | Покрыт | [`test_threads_keeps_finished_runs_and_missing_project_directories`](../../../tests/test_codefab_history.py)<br>[`test_a_chosen_project_filters_the_history_until_all_projects`](../../../tests/test_codefab_history.py) | — |
| EC-04 | [CF-06](cf-06.md), [CF-08](cf-08.md), [CF-28](cf-28.md) | Покрыт | [`test_search_by_feature_or_request_combines_with_the_project_filter`](../../../tests/test_codefab_history.py)<br>[`test_filter_and_search_last_while_the_console_is_open_and_explain_no_result`](../../../tests/test_codefab_history.py)<br>[`test_back_from_a_card_returns_to_the_history_with_the_same_filter_and_search`](../../../tests/test_codefab_thread_card.py)<br>[`test_threads_shows_only_the_latest_state_of_a_thread`](../../../tests/test_codefab_history.py)<br>[`test_the_way_from_a_start_to_a_recovered_run`](../../../tests/test_codefab_acceptance.py) | — |
| EC-05 | [CF-02](cf-02.md), [CF-07](cf-07.md), [CF-08](cf-08.md), [CF-28](cf-28.md) | Покрыт | [`test_the_time_is_saved_with_the_result_of_the_step`](../../../tests/test_codefab_updated_at.py)<br>[`test_steps_without_a_model_are_timed`](../../../tests/test_codefab_updated_at.py)<br>[`test_reading_and_technical_checkpoints_keep_the_time`](../../../tests/test_codefab_updated_at.py)<br>[`test_history_shows_the_latest_change_first`](../../../tests/test_codefab_history.py)<br>[`test_the_finished_step_moves_its_thread_to_the_top_of_the_history`](../../../tests/test_codefab_background.py) | — |
| EC-06 | [CF-07](cf-07.md), [CF-08](cf-08.md), [CF-27](cf-27.md), [CF-28](cf-28.md) | Покрыт | [`test_history_orders_equal_times_by_id_and_puts_unknown_times_last`](../../../tests/test_codefab_history.py)<br>[`test_legacy_threads_come_after_timed_ones_in_thread_id_order`](../../../tests/test_codefab_legacy.py)<br>[`test_the_time_of_a_thread_saved_without_one_is_unknown`](../../../tests/test_codefab_updated_at.py) | — |
| EC-07 | [CF-09](cf-09.md), [CF-10](cf-10.md), [CF-19](cf-19.md), [CF-28](cf-28.md) | Покрыт | [`test_the_card_of_the_chosen_row_shows_the_whole_run_and_its_current_actions`](../../../tests/test_codefab_thread_card.py)<br>[`test_the_card_at_the_merge_gate_shows_the_task_and_the_pull_request`](../../../tests/test_codefab_thread_card.py)<br>[`test_questions_and_fixed_choices_show_their_answer_forms`](../../../tests/test_codefab_thread_card.py)<br>[`test_a_stopped_run_shows_the_stage_it_resumes_at`](../../../tests/test_codefab_thread_card.py)<br>[`test_an_action_on_an_outdated_card_is_refused_and_shows_the_current_one`](../../../tests/test_codefab_resume.py) | — |
| EC-08 | [CF-00](cf-00.md), [CF-01](cf-01.md), [CF-03](cf-03.md), [CF-12](cf-12.md), [CF-13](cf-13.md), [CF-14](cf-14.md), [CF-15](cf-15.md), [CF-16](cf-16.md), [CF-28](cf-28.md) | Покрыт | [`test_the_chosen_profile_is_saved_for_every_role_and_used`](../../../tests/test_codefab_start.py)<br>[`test_an_unqualified_choice_is_refused_before_any_agent_call`](../../../tests/test_codefab_start.py)<br>[`test_the_reviewer_only_api_client_is_refused`](../../../tests/test_codefab_start.py)<br>[`test_a_provider_the_project_forbids_cannot_be_started`](../../../tests/test_codefab_start.py)<br>[`test_model_does_not_offer_a_reviewer_only_client_for_the_workflow`](../../../tests/test_codefab_model_options.py)<br>[`test_a_level_the_catalog_does_not_declare_is_refused_before_any_launch`](../../../tests/test_codefab_codex_effort.py)<br>[`test_a_level_the_client_does_not_declare_is_refused_before_any_launch`](../../../tests/test_codefab_claude_effort.py) | Допуск effort, отличного от применяемого по умолчанию, проверен на записях, созданных тестом |
| EC-09 | [CF-13](cf-13.md), [CF-17](cf-17.md), [CF-20](cf-20.md), [CF-28](cf-28.md) | Покрыт | [`test_model_changed_at_a_gate_is_on_the_card_of_a_new_console`](../../../tests/test_codefab_waiting_profile.py)<br>[`test_effort_changed_at_a_gate_is_on_the_card_of_a_new_console`](../../../tests/test_codefab_waiting_profile.py)<br>[`test_the_next_call_after_a_separate_resume_uses_the_new_settings`](../../../tests/test_codefab_waiting_profile.py)<br>[`test_the_way_from_a_start_to_a_recovered_run`](../../../tests/test_codefab_acceptance.py) | — |
| EC-10 | [CF-00](cf-00.md), [CF-02](cf-02.md), [CF-03](cf-03.md), [CF-20](cf-20.md), [CF-21](cf-21.md), [CF-28](cf-28.md) | Покрыт | [`test_a_model_asked_during_a_call_is_used_by_the_next_one`](../../../tests/test_codefab_apply_pending.py)<br>[`test_an_effort_asked_during_a_call_is_used_by_the_next_one`](../../../tests/test_codefab_apply_pending.py)<br>[`test_the_pending_model_survives_a_restart_and_the_call_keeps_the_old_one`](../../../tests/test_codefab_pending_profile.py)<br>[`test_a_change_of_a_running_thread_leaves_its_profile_alone`](../../../tests/test_codefab_background.py) | — |
| EC-11 | [CF-02](cf-02.md), [CF-03](cf-03.md), [CF-18](cf-18.md), [CF-20](cf-20.md), [CF-22](cf-22.md), [CF-24](cf-24.md), [CF-28](cf-28.md) | Покрыт | [`test_the_shown_pending_choice_is_cancelled_during_its_call`](../../../tests/test_codefab_cancel_pending.py)<br>[`test_a_console_with_an_older_card_cannot_cancel_a_newer_choice`](../../../tests/test_codefab_cancel_pending.py)<br>[`test_a_choice_made_on_a_card_older_than_the_pending_one_is_refused`](../../../tests/test_codefab_pending_profile.py)<br>[`test_a_change_made_by_another_console_is_not_overwritten_silently`](../../../tests/test_codefab_waiting_profile.py) | Окна сбоя внутри записи выбора перечислены в [CF-24](cf-24.md) |
| EC-12 | [CF-01](cf-01.md), [CF-12](cf-12.md), [CF-17](cf-17.md), [CF-21](cf-21.md), [CF-28](cf-28.md) | Покрыт | [`test_a_lost_admission_blocks_the_next_call`](../../../tests/test_codefab_apply_pending.py)<br>[`test_admitted_again_the_blocked_call_takes_the_pending_one`](../../../tests/test_codefab_apply_pending.py)<br>[`test_the_human_chooses_another_model_for_the_blocked_call`](../../../tests/test_codefab_apply_pending.py)<br>[`test_a_blocked_call_is_not_listed_as_used`](../../../tests/test_codefab_invocations.py) | — |
| EC-13 | [CF-02](cf-02.md), [CF-14](cf-14.md), [CF-15](cf-15.md), [CF-18](cf-18.md), [CF-21](cf-21.md), [CF-23](cf-23.md), [CF-24](cf-24.md), [CF-28](cf-28.md) | Покрыт | [`test_a_failed_call_repeated_by_retry_takes_the_pending_one`](../../../tests/test_codefab_apply_pending.py)<br>[`test_a_choice_left_at_a_gate_is_used_by_the_first_call_after_it`](../../../tests/test_codefab_apply_pending.py)<br>[`test_the_card_names_the_profile_each_call_used`](../../../tests/test_codefab_invocations.py)<br>[`test_a_later_choice_changes_no_past_call`](../../../tests/test_codefab_invocations.py)<br>[`test_recovery_does_not_repeat_a_finished_push_and_pr`](../../../tests/test_codefab_recovery.py)<br>[`test_a_model_changed_at_the_merge_gate_repeats_no_commit_push_or_pr`](../../../tests/test_codefab_apply_pending.py)<br>[`test_the_way_from_a_start_to_a_recovered_run`](../../../tests/test_codefab_acceptance.py) | Повтор внешней операции после сбоя учтён в EC-17 |
| EC-14 | [CF-06](cf-06.md), [CF-09](cf-09.md), [CF-13](cf-13.md), [CF-23](cf-23.md), [CF-27](cf-27.md), [CF-28](cf-28.md) | Покрыт | [`test_status_in_the_console_shows_unknown_values_and_saves_nothing`](../../../tests/test_codefab_legacy.py)<br>[`test_resume_pins_the_model_of_the_next_call_only`](../../../tests/test_codefab_legacy.py)<br>[`test_calls_made_before_the_records_are_not_given_the_later_profile`](../../../tests/test_codefab_invocations.py)<br>[`test_a_legacy_thread_pins_future_settings_and_leaves_past_calls_unknown`](../../../tests/test_codefab_pinned_profile.py) | — |
| EC-15 | [CF-19](cf-19.md), [CF-26](cf-26.md), [CF-28](cf-28.md) | Покрыт | [`test_a_cancelled_command_takes_no_action`](../../../tests/test_codefab_terminal.py)<br>[`test_a_narrower_terminal_keeps_the_typed_line`](../../../tests/test_codefab_terminal.py)<br>[`test_progress_in_a_narrowed_terminal_keeps_input_id_status_and_navigation`](../../../tests/test_codefab_terminal.py)<br>[`test_the_finished_step_shows_its_card_and_keeps_the_unfinished_input`](../../../tests/test_codefab_background.py)<br>[`test_the_card_shows_the_request_and_the_questions_escaped`](../../../tests/test_codefab_terminal.py)<br>[`test_the_summary_of_a_new_run_shows_the_request_and_the_path_escaped`](../../../tests/test_codefab_terminal.py) | — |
| EC-16 | [CF-10](cf-10.md), [CF-11](cf-11.md), [CF-16](cf-16.md), [CF-17](cf-17.md), [CF-27](cf-27.md), [CF-28](cf-28.md) | Частично | [`test_nothing_is_pushed_without_an_accept_at_the_push_gate`](../../../tests/test_codefab_resume.py)<br>[`test_the_push_of_a_legacy_run_still_needs_the_human_accept`](../../../tests/test_codefab_legacy.py)<br>[`test_a_legacy_gate_refuses_what_it_does_not_take`](../../../tests/test_codefab_legacy.py)<br>[`test_a_legacy_role_that_changes_other_files_escalates`](../../../tests/test_codefab_legacy.py)<br>[`test_a_legacy_run_without_the_sandbox_is_refused_before_a_call`](../../../tests/test_codefab_legacy.py)<br>[`test_the_checks_run_again_when_the_start_is_confirmed`](../../../tests/test_codefab_start.py) | Изоляция скрытых тестов и запреты путей Developer и QA через slash-команды не проверены, только прежними тестами ядра и адаптеров |
| EC-17 | [CF-00](cf-00.md), [CF-02](cf-02.md), [CF-03](cf-03.md), [CF-18](cf-18.md), [CF-19](cf-19.md), [CF-24](cf-24.md), [CF-25](cf-25.md), [CF-28](cf-28.md) | Частично | [`test_quit_during_a_call_names_the_choices_and_no_returns_to_the_run`](../../../tests/test_codefab_quit.py)<br>[`test_a_confirmed_exit_waits_for_the_node_and_keeps_what_recovery_needs`](../../../tests/test_codefab_quit.py)<br>[`test_the_next_console_shows_the_stopped_run_and_continues_it_once`](../../../tests/test_codefab_quit.py)<br>[`test_a_worker_lost_before_the_boundary_is_unknown_not_stopped`](../../../tests/test_codefab_quit.py)<br>[`test_a_run_lost_after_a_node_was_saved_continues_after_that_node`](../../../tests/test_codefab_recovery.py)<br>[`test_the_card_shows_a_run_with_a_confirmed_owner_as_running`](../../../tests/test_codefab_execution_owner.py)<br>[`test_the_way_from_a_start_to_a_recovered_run`](../../../tests/test_codefab_acceptance.py) | Открыт пункт 3 [CF-24](cf-24.md): сбой между commit или push и checkpoint узла не проверен и может повторить внешнюю операцию |

Ссылки ведут на файл, имя указывает тест в нём. «Покрыт» означает offline-проверку с fake моделью и fake внешними операциями, «Частично» означает, что названная часть критерия не проверена. Все тесты таблицы входят в `make check`. Локальный полный прогон выполнен до добавления последних тестов (EC-08 и смена модели на гейте merge в EC-13), они запускались целевыми файлами; `make check` на head PR выполняет CI. Команды и результаты записаны в [CF-28](cf-28.md). Реальные вызовы моделей не выполнялись (live admission не проверялся).

## Проверки и поставка

Целевые тесты, форматирование, полный `make check` и применимые mutation проверки выполняются в Docker по правилам проекта. Точные команды и используемый существующий образ записываются в отчёте каждой реализации. На хосте продуктовые тесты не запускаются. `make mutation` применяется при изменении graph или его тестов. Для LLM-адаптеров и их тестов действует соответствующий `make mutation-llm` согласно актуальному AGENTS.md. Финальная проверка не подменяется только целевыми тестами.

Изменения config и флагов запуска требуют предусмотренного self-test. Evals и действующий допуск проверяются для выбранных реально поддерживаемых профилей. Реальные вызовы и расход токенов требуют разрешения человека. Offline-проверки с fake процессами подтверждают передачу параметров и ошибки, но не заявляют фактический допуск нового сочетания модели и effort.

После изменения production-кода выполнить `make context-refresh` и `make context-verify` с установленным skill, обновить затронутые prose-страницы. Согласованные поведенческие изменения синхронизируются с основной спецификацией, factory rules, workflow, architecture и development reference в том же изменении. Промпты и права меняются только при необходимости контракта.

Одна карточка поставляется отдельным небольшим изменением после её зависимостей. Перед PR записываются RED/GREEN, проверки и ограничения. Push, merge, пакетные и средовые операции следуют правилам одобрения проекта. Этот PR публикует спецификацию и план, продуктовая реализация начинается отдельными задачами после gates.

## Риски и проверка

| Риск | Последствие | Проверка |
|---|---|---|
| Повтор внешнего эффекта после сбоя | Дублирование commit, push или PR | CF-21 и CF-24 с fake внешними портами и точками сбоя |
| Два владельца или устаревшее меню | Потеря решения пользователя | CF-18 и CF-22 с двумя клиентами и барьерами |
| Старые checkpoint без параметров | Выдуманная история или несовместимость | CF-07, CF-13 и CF-27 на старых fixtures |
| Effort без фактической поддержки | Отказ вызова или неверная квалификация | CF-01, CF-12, CF-14 и CF-15 |
| Долгий вызов блокирует UI | Невозможность сменить модель во время работы | CF-19–CF-21 через управляемый TTY |
| Избыточный daemon или catalog framework | Увеличение объёма первой версии | CF-02/CF-03 выбирают минимальный проверяемый вариант |

## Открытые решения

Ответы CF-00–CF-03 пока отсутствуют. Их не следует заменять предположением, что публикация плана является одобрением. Названия новых модулей в карточках — кандидаты до утверждения контракта. Все Story остаются незавершёнными.
