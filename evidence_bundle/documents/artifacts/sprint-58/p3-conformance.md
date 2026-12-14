# P3 conformance — đối chiếu ROADMAP §P3 trên một candidate (S58-T06)

**Candidate:** `main` tại `2e44b19b3c71a5e75ce1264156754d888515876f`
("checkpoint(s58-t03): invoke callbacks preserving rights (R-S58-T03 r1 PASS)")
cộng thay đổi chưa commit của S58-T04 (package consumer + test/runner) và
S58-T05 (bốn file docs). Cây code đã commit (`src/`, `examples/`, các test
đã tracked, `pyproject.toml`) không khác HEAD tại lúc nghiệm thu:
`git diff HEAD -- src examples tests pyproject.toml` rỗng. Ba wheel trong
attempt này được build từ đúng cây làm việc đó (§1).

Các file chưa commit thuộc candidate và SHA-256 khi nghiệm thu:

| Path | SHA-256 |
|---|---|
| `CHANGELOG.md` | `48ebe7fb…5849d23` |
| `README.md` | `be140460…aca7c937` |
| `docs/dev/README.md` | `4205a076…a3433dfa` |
| `docs/dev/replenishment-quickstart.md` | `931b1b75…acbdb73` |
| `consumer_packages/host_tool_consumer/README.md` | `c553b985…6cdecf7` |
| `consumer_packages/host_tool_consumer/pyproject.toml` | `36d146da…85050467660b53` |
| `consumer_packages/host_tool_consumer/src/host_tool_consumer/__init__.py` | `228de9a5…ca434bcc1ce6aef` |
| `consumer_packages/host_tool_consumer/src/host_tool_consumer/client.py` | `f8c94d06…099fb31bf165e24d` |
| `consumer_packages/host_tool_consumer/src/host_tool_consumer/inputs.py` | `bd1784ae…831a0b52424b769381564f9b51a834` |
| `consumer_packages/host_tool_consumer/src/host_tool_consumer/pydantic_inputs.py` | `a0b8b5d0…0f338397e418e76bb616100a510daade3ac92b2d66` |
| `tests/external_tool_consumer_runner.py` | `0f26df8c…90d24d4970c4748ed53ac3d8f49db3b` |
| `tests/test_external_tool_consumer.py` | `19bf63d2…176f3ec3` |

`docs/sprint-plans/sprint-58.md` cũng bẩn trong cây làm việc nhưng thuộc
Main, không phải đường chạy hay claim của hồ sơ này.

**Claim bị chặn bởi hồ sơ này:** *Developer Preview trên candidate này, ở
profile lab đã ghi: SQLite file-backed cục bộ, adapter đọc tham chiếu
ngoài core, plugin/registry và execution strategy do host chọn tường
minh, consumer Python/AI cục bộ gửi callback qua dispatcher thật tới
policy/engine thật, security provider do host nối* — bảy mục ROADMAP §P3
đối chiếu bên dưới. Hồ sơ không kết luận production, hosted model tự
chọn tool, transport/MCP/wire ổn định công khai, SLA, production/pilot,
P4 hay M4–M6; không suy parity PostgreSQL/Databricks mới (chỉ kế thừa
disposition đã kiểm ở S48, không suy thêm).

**Nhãn disposition:** `verified` = quan sát trực tiếp trong attempt này
trên candidate (journey cài non-editable §3 hoặc suite re-run §4);
`refused` = quan sát trực tiếp một refusal có chủ ý (đã chạy và bị từ
chối, không phải "không chạy được"); `not evaluated` = không chạy/không
claim trong attempt này. Proof lịch sử S55–S58-T01–T05 chỉ là provenance
của từng capability; mọi ô `verified`/`refused` dưới đây là quan sát mới
của T06. `docs/sprint-plans/sprint-58.md` (Main sở hữu) không được tính
là bằng chứng.

## 1. Candidate cài non-editable ngoài checkout

Ba wheel build từ cây làm việc của candidate bằng đúng khối lệnh mục 9.1
của quickstart (`docs/dev/replenishment-quickstart.md`), cài `--no-deps`
vào venv mới; mọi lệnh chạy với cwd ngoài cây checkout trong scratch
`.tmp/s58-t06/work/` (đã xóa sau kiểm, cùng toàn bộ scratch):

| Hạng mục | Giá trị quan sát |
|---|---|
| Wheel core | `codology-0.1.0-py3-none-any.whl`, SHA-256 `0b9c9363…20d8` |
| Wheel adapter | `codology_replenishment_reference_adapter-0.1.0-py3-none-any.whl`, SHA-256 `5654c690…ed5e` |
| Wheel consumer | `codology_host_tool_consumer-0.1.0-py3-none-any.whl`, SHA-256 `c530cea0…05cf7816` |
| Cài đặt | `uv venv` (CPython 3.13.17) + `uv pip install --no-deps` cả ba wheel; `codology.__file__`, `host_tool_consumer.__file__` và `replenishment_reference_adapter.__file__` đều nằm trong `venv/Lib/site-packages/…` — cài non-editable, không editable link về checkout, `src/` của checkout không có trên `sys.path` |
| Base không kéo dependency tích hợp | Trước khi cài extra: `pydantic_present: False` trong venv ba-wheel; SDK Preview đúng 11 tên; import consumer không nạp `codology.host` vào `sys.modules` |

Host wiring trong journey (§3) là code của host (declarations/snapshot
của ví dụ replenishment, session/grants/catalog của runner) — đúng ranh
giới của hai suite cài-sạch (§4): core, adapter và consumer luôn resolve
từ wheel đã cài, checkout chỉ cung cấp wiring phía host. Journey không
sửa core.

## 2. Ma trận ROADMAP §P3

ROADMAP §P3 liệt kê bảy mục (`docs/ROADMAP.md`, mục "P3 — Extensibility").
Mỗi hàng gắn một đường chạy cụ thể của attempt này.

| # | Mục ROADMAP §P3 | Đường chạy (attempt này) | Expected | Observed | Oracle | Disposition |
|---|---|---|---|---|---|---|
| 1 | Adapter SDK | §3 J1 (activate qua registry từ wheel adapter + đọc typed) + §4 suite adapter 14-test group | SDK Preview hẹp; bind tường minh theo snapshot/capability/mapping version của host; đọc đúng phạm vi grant; đường ghi qua adapter chỉ-đọc bị từ chối trước handler | SDK đúng 11 tên; sau activate đọc đúng 2 product trong tenant/scope của grant (`Sample Gadget`, `Sample Widget`; hàng tenant khác/scope khác bị loại); suite adapter: decision khớp fixture built-in, `test_order_attempt_refuses_before_handler_without_writes_or_fallback` pass với counts trước/sau bằng nhau | Raw-SQL observer trên physical layout riêng của adapter (`dim_*/fact_*`) + so khớp decision built-in trong suite; journey đếm từ `QueryPolicy`/grant của host, không tin số đếm của provider | **verified** (đọc, lab); đường ghi **refused** theo thiết kế |
| 2 | Plugin architecture | §3 J1/J2: `PluginRegistry` + pin `replenishment.reference-read@0.1.0`/distribution | Đăng ký từ metadata không kích hoạt; chỉ activate tường minh mới lộ route; pin sai bị từ chối lúc đăng ký | Trước đăng ký module chưa import (`True`); sau `register_installed()` được `('replenishment.reference-read',)` nhưng `is_active` vẫn `False`; pin `9.9.9` bị `PluginNotAllowed` với distribution/version không khớp đã pin; activate rồi mới `is_active=True` | Trạng thái registry tự quan sát + suite `test_plugin_registry.py`/`test_plugin_lifecycle.py` (§4, 71 passed) | **verified** |
| 3 | Lifecycle hooks | §3 J1 marks + §4 lifecycle suite | `on_activate`/`on_deactivate` chạy qua registry, chỉ mang mark không nhạy cảm; deactivate đóng adapter; lỗi hook không lộ route một nửa | Marks đúng thứ tự: `activated replenishment.reference-read@0.1.0 (api 1)` khi activate, thêm `deactivated …` khi deactivate, sau đó inactive; suite lifecycle (start/stop order, hook-failure cleanup, deactivate-failure withdraws, reference marks) pass | Recorder của host nhận mark; suite lifecycle đếm lần chạy hook/factory (§4) | **verified** |
| 4 | Custom execution strategies | §3 J2 (default + selection chưa đăng ký) + §4 executor/invoke suites | Không chọn = inline; đã chọn thì qua registry đã activate; resolve/handoff bị từ chối là `DISPATCH_REFUSED` trước execution, không fallback inline | `resolve_execution_strategy()` mặc định `None`; selection chưa đăng ký bị `DispatchRefused: the selected execution strategy is not registered.`; suite executor + `test_tool_invoke.py` (commit qua strategy đã chọn, thu hồi giữa submit/execute zero-write, strategy từ chối handoff không fallback) pass | Recording strategy + observer ledger/order trong `test_tool_invoke.py`; đếm submit của host (§4) | **verified** |
| 5 | Security providers | §4 `test_security_provider.py` (trong nhóm 71 passed) | Provider đang active được host mint quyết định; provider lỗi/đổi nguồn/kiểu verdict sai đều deny mà không tái dùng allow cũ; allow của provider không bỏ qua live claims bắt buộc | Cả 12 test pass: allow đúng, source change thấy ở operation kế, provider error deny không reuse allow trước, non-boolean/inactive/handle-thiếu-method deny, allow không bypass mandatory claims, snapshot/principal/approval callback cùng một cửa | Provider probe của host tự đổi nguồn giữa chừng; observer authority/ledger không đổi khi deny (§4) | **verified** (lab) |
| 6 | AI tool exposure | §3 J3/J4 (consumer qua catalog thật) + §4 `test_tool_catalog/preview/invoke.py` | Catalog chỉ xuất tool đã allowlist + đúng pin; schema chỉ business input/opaque handle; preview không ghi; invoke qua dispatcher thật tới policy/engine thật; thu hồi quyền từ chối trước ghi | Publication đúng 4 tên; preview `planned` với observer 0 thay đổi; invoke `COMMITTED` đúng Action, replay cùng key `deduplicated`; 6 ca client-refused `dispatched_delta=0`, 4 ca direct-host + forged-handle refusal đồng nhất với counts cuối không đổi (§3) | Connection SQLite độc lập đọc order/budget/ledger (§3 J3); write-observer và counts trong suites (§4) | **verified** trong phạm vi callback cục bộ qua dispatcher thật; hosted model tự chọn tool: **not evaluated** |
| 7 | Integration với hệ sinh thái Python | §1 cài ba wheel + §3 J5 leg pydantic + §4 suite consumer | Package/client tham chiếu cài riêng, dùng bề mặt đã công bố; dependency tích hợp là extra tùy chọn; input sai bị chặn cả ở client lẫn khi đi thẳng vào host | Base venv vắng pydantic; sau extra `integration` (pydantic 2.14.4) leg pydantic đi trọn flow tới cùng `COMMITTED`, hai ca input sai `ValidationError` với `dispatched_delta=0`; bốn ca đi thẳng host bị refusal đồng nhất, zero write thêm; METADATA base không khai dependency (suite consumer, §4) | Suite consumer đọc METADATA wheel + observer độc lập; journey §3 đo lại bằng SQL độc lập | **verified** |

Bảy mục ROADMAP §P3 đều được quan sát trực tiếp trên candidate xác định
(§1) ở profile lab: adapter SDK ngoài core, plugin architecture +
lifecycle hooks, custom execution strategy (mặc định inline và đường đã
chọn), security provider do host nối, AI tool exposure qua callback
thật, và tích hợp hệ sinh thái Python từ wheel cài riêng. Hai ranh giới
cần đọc đúng: (a) hàng AI tool exposure chỉ chứng minh exposure/callback
qua consumer cục bộ tới dispatcher/policy/engine thật — không phải
proof một hosted model tự chọn tool; (b) adapter tham chiếu vẫn chỉ-đọc:
đường ghi qua nó là **refused** theo thiết kế, không phải capability đã
chứng minh.

## 3. Journey cài non-editable: lệnh, expected vs observed

Mọi lệnh dưới đây chạy bằng interpreter của venv §1 với cwd ngoài
checkout; tiền tố đường dẫn rút gọn thành `PY` trong bảng. Script journey
là scratch ngoài candidate (`.tmp/s58-t06/work/journey.py`, đã xóa cùng
scratch sau kiểm); các lệnh smoke/probe là đúng lệnh mục 9.1–9.2 của
quickstart công bố, chỉ đổi đường venv.

### J1 — Adapter: probe đăng ký → activate → đọc → deactivate (dương + vòng đời)

- **Expected:** đăng ký không kích hoạt; activate chạy factory/hook đúng
  một lần và đọc đúng phạm vi grant; deactivate đóng adapter và thu route.
- **Observed:** `plugin_before_import_free=True`,
  `plugin_registered=['replenishment.reference-read']`,
  `plugin_active_after_register=False`; sau `activate` (config chứa
  `binding_request` của host + `source_path` + recorder):
  `active_after_activate=True`, marks
  `['activated replenishment.reference-read@0.1.0 (api 1)']`; truy vấn
  typed qua handle đã activate trả `product_count=2`, tên đã sắp xếp
  `['Sample Gadget', 'Sample Widget']` (hai hàng tenant `south`/scope
  `apac` trong cùng DB bị loại bởi grant/scope); sau `deactivate`:
  `active_after_deactivate=False`, marks thêm đúng một dòng `deactivated …`.
- **Phân biệt:** đây là đường đọc dương, không phải ghi; attempt ghi qua
  adapter này bị từ chối ở suite (§4,
  `test_order_attempt_refuses_before_handler_without_writes_or_fallback`,
  counts không đổi, không fallback backend built-in).

### J2 — Lỗi cấu hình: pin sai và strategy chưa chọn đúng (không dispatch, không ghi)

- **Expected:** lỗi cấu hình xảy ra phía host trước mọi dispatch;
  selection chưa đăng ký/không active là `DISPATCH_REFUSED` dứt khoát,
  không lặng lẽ inline.
- **Observed:** pin plugin `9.9.9` → `PluginNotAllowed: plugin
  'replenishment.reference-read' is installed but its distribution or
  version does not match the host selection
  ('codology-replenishment-reference-adapter'=='9.9.9')`;
  `resolve_execution_strategy()` không tham số → `None` (inline mặc
  định); cặp `(registry, selection)` chưa đăng ký →
  `DispatchRefused: the selected execution strategy is not registered.`
  Cả ba đều là kết quả dứt khoát tại điểm chọn, không dispatch gì cả:
  khác hẳn refusal lúc chạy (J4) và pending/unknown (§4 baseline).

### J3 — Consumer base: query → resolve → preview (0 ghi) → invoke (1 ghi) → replay (retry đúng nghĩa)

Chạy host runner của suite consumer bằng venv python (§1) từ cwd ngoài
checkout, `--mode base`; host registry/catalog pins thuộc host wiring,
consumer nhận đúng `publication()` + dispatcher do host tiêm.

- **Expected:** preview không ghi/không gửi; invoke commit đúng một lượt;
  gửi lại cùng `request_key` + cùng intent là replay `deduplicated`, không
  ghi thêm; thiếu quyền đọc kết quả không bao giờ được đọc thành rollback.
- **Observed:** publication đúng
  `['host_read_query', 'host_read_resolve', 'host_business_invoke', 'host_business_preview']`;
  `preview_status=planned`, counts sau preview bằng counts trước
  (order `PENDING_APPROVAL`/None/v1, budget reserved 0/v1, ledger 0),
  write-observer 0; invoke → `invoke_status=COMMITTED`,
  `invoke_request_key=req-consumer-1`, counts sau invoke: order
  `APPROVED/40000/v2`, budget reserved 40000/v2, ledger 1,
  write-observer 2; replay cùng key → `replay_deduplicated=True`,
  counts cuối không đổi.
- **Oracle độc lập** (connection SQLite riêng, `mode=ro`, đọc lại DB của
  runner): `purchase_orders` có `PO-1/tenant-a/team-1/APPROVED/40000/v2`;
  `budgets` B của cùng tenant/scope có `reserved=40000, version=2,
  available_after_reservation=60000`; `request_ledger` đúng một dòng
  `tenant-a / consumer-requester / procurement.approve_purchase_order /
  req-consumer-1 / COMMITTED` kèm `execution_id` và intent fingerprint —
  khớp reply mà không tin reply.

### J4 — Refusal hai tầng (client chặn trước dispatch ≠ host từ chối sau dispatch)

- **Client (chưa dispatch):** sáu ca đều `dispatched_delta=0` và message
  chỉ nêu tên field: `schema_extra_tenant` ("arguments carry an
  unpublished field"), `schema_missing_key` ("request_key must be
  present"), `schema_bad_enum`, `schema_unknown_tool`,
  `typed_amount` ("amount_minor must be an integer"), `typed_limit_bool`.
- **Host (đã dispatch):** handle giả qua client (`client_forged_handle`,
  `dispatched_delta=1`) và bốn ca đi thẳng vào host đều trả refusal đồng
  nhất không lộ chi tiết: `invoke refused` ×3 (extra field, amount dạng
  chuỗi, forged handle), `preview refused`, `read refused`. Counts cuối
  của J3 không đổi sau mọi ca này — zero write thêm, không order nào bị
  tạo cho các ca hỏng.
- **Phân biệt retry:** các refusal này là trả lời dứt khoát, sửa input/
  quyền/handle rồi gửi lại mới là lượt chạy — khác hẳn replay deduplicated
  ở J3 (cùng key + cùng intent, không ghi thêm) và khác lỗi cấu hình ở J2
  (chưa dispatch lần nào, phía host tin cậy).

### J5 — Leg pydantic (extra tùy chọn): cùng flow, cùng outcome

- **Expected:** chỉ sau khi cài extra `[integration]` mới có pydantic;
  model chặn input sai trước dispatch; leg đúng đi tới cùng một COMMITTED.
- **Observed:** `pydantic_version=2.14.4`; hai ca sai
  (`pydantic_amount`, `pydantic_extra`) đều `error_count=1,
  dispatched_delta=0`; flow query/preview/invoke tới
  `invoke_status=COMMITTED` với counts cuối giống hệt J3, và observer SQL
  độc lập thấy cùng một order/budget/ledger (execution_id khác do DB
  riêng của lượt).

### J6 — Write/refusal/failure/retry ở ranh giới invoke qua strategy (suite trên candidate)

Các ca dưới đây quan sát bằng suite re-run §4 trên đúng candidate (không
phải lượt chạy journey riêng), ghi để phân biệt bốn loại kết quả:

- **Write dương:** `test_invoke_via_catalog_through_strategy_commits_with_request_identity`
  và parity `test_catalog_invoke_matches_direct_host_invoke_outcome`
  (cùng Action, cùng outcome ngoài execution_id).
- **Refusal trước ghi:** `test_revoked_permission_refuses_invoke_before_any_write`
  (từng quyền gốc/con/read/write thu hồi riêng), thu hồi giữa submit và
  execute `test_revocation_between_submit_and_execution_refuses_without_writing`,
  strategy từ chối handoff / selection inactive
  `test_strategy_refusal_and_inactive_selection_write_nothing` — mọi ca
  observer không đổi, không fallback inline.
- **Commit đứng nhưng giấu receipt (không phải rollback):**
  `test_missing_result_read_hides_receipt_without_claiming_rollback` —
  thiếu quyền result-read: commit đã đứng trong ledger, reply là refusal
  đồng nhất không lộ execution, replay cùng key sau khi cấp lại quyền
  trả đúng stored execution.
- **Failure/unknown ở ranh giới commit cục bộ (baseline):** nhóm baseline
  §4 gồm `test_replenishment_composed_recovery.py` (fault tại commit thật,
  `CONFIRMED_NOT_COMMITTED`/`UNKNOWN`/`INTENT_CONFLICT`, reconcile scoped)
  — đối soát cùng scope + `request_key` gốc, không mint key mới; giữ
  nguyên disposition của P2 cho các đường này (§6).

## 4. Re-run tập trung trên candidate

Cây code chạy các suite này trùng cây đã đóng wheel (§1): tracked
`src/examples/tests` không khác HEAD; journey §3 là đường chạy từ wheel
đã cài non-editable. Hai lớp bằng chứng bổ sung nhau đúng ranh giới đó.

| Nhóm | Lệnh (đều `uv run pytest … -q`) | Kết quả quan sát |
|---|---|---|
| Installed-candidate (tự build wheel, chạy ngoài checkout) | `tests/test_external_tool_consumer.py tests/test_external_replenishment_adapter.py` | **14 passed** in 15.43s |
| Tool surface + caller host bị ảnh hưởng | `tests/test_tool_catalog.py tests/test_tool_preview.py tests/test_tool_invoke.py tests/test_host_invoke.py tests/test_host_business.py tests/test_import_boundaries.py` | **65 passed** in 23.32s |
| Plugin/security/strategy (S56/S57) | `tests/test_plugin_registry.py tests/test_plugin_lifecycle.py tests/test_security_provider.py tests/test_replenishment_host_dispatch.py tests/test_replenishment_executor_strategy.py tests/test_replenishment_strategy_invariants.py` | **71 passed** in 13.65s |
| Baseline SQLite/P2 bị ảnh hưởng + host record/durable | `tests/test_host_durable_approval.py tests/test_host_record.py tests/test_preview_planning.py tests/test_preview_invoke_recheck.py tests/test_request_ledger.py tests/test_relay.py tests/test_object_set_fixture.py tests/test_replenishment_read_profile.py tests/test_replenishment_preview_journey.py tests/test_replenishment_composed_preview.py tests/test_replenishment_composed_replay.py tests/test_replenishment_composed_recovery.py` | **147 passed** in 127.02s |

Tổng fresh trong attempt này: **297 passed**. Một failure môi trường đã
ghi từ trước, không liên quan candidate (không đụng launcher/operator;
toàn bộ `src/` trùng HEAD): chạy riêng
`test_real_omp_operator_handshake_without_provider_credentials` →
**1 failed**, `OperatorSessionRefused: operator session was not accepted`
(bản omp trong môi trường lệch bản host ghim; cùng failure đã ghi ở
S58-T01/T02/T03). Failure này ghi nguyên trạng, không sửa trong attempt.

Lane installed-candidate cũ của M2/M3 (`tests/test_installed_*.py`, …) pin
các revision cũ: **not evaluated** cho candidate này, như tiền lệ
S54-T05; thay vào đó nhóm installed-candidate của P3 ở trên tự build
wheel của candidate này và chạy ngoài checkout.

## 5. Đối chiếu tiêu chí nghiệm thu sprint 58

| Tiêu chí | Đường chứng minh | Disposition |
|---|---|---|
| 1. Tool AI allowlist + ghim definition/revision; schema chỉ business input/opaque handle; tool quan sát/preview và invoke riêng; không công bố credential/SQL/principal/grant/scope nội bộ, consumer không tự dựng ref/authority; catalog không cấp quyền; mỗi callback kiểm session, policy live, quyền riêng và result-read; preview zero delta; invoke thiếu/thu hồi quyền từ chối trước ghi; invocation được phép cùng outcome/receipt như đường host không qua AI | J3/J4 + §4 nhóm tool surface (`test_tool_catalog.py` 11 test gồm pin-refuse lúc dựng và refusal đồng nhất, `test_tool_preview.py`, `test_tool_invoke.py` gồm từng quyền thu hồi riêng và cửa result-read) | **verified** (lab) |
| 2. Consumer tham chiếu cài riêng, gói tùy chọn nối typed input với tool host, chạy ngoài checkout chỉ bằng bề mặt công bố; client validation không thay enforcement của host; base wheel không kéo dependency AI/SDK backend; SQLite local-only giữ nguyên hành trình | §1 + J3–J5 + §4 nhóm installed-candidate và baseline | **verified** |
| 3. Nghiệm thu cả bảy mục ROADMAP §P3 trên đúng candidate/profile lab với expected/observed/oracle; walkthrough độc lập theo tài liệu chỉ dùng wheel và package tham chiếu, không sửa core; cùng Action cục bộ/qua host có policy, ca deny zero-write và tool dispatch thực; nhãn `verified`/`refused`/`not evaluated` theo operation/profile; không suy parity PostgreSQL/Databricks, hosted model/provider hay MCP/wire stable, SLA, production/pilot, P4, M4–M6 | Hồ sơ này (§2–§4) | **verified trong phạm vi ghi ở §2/§6**; các claim ngoài phạm vi: **not evaluated** |

## 6. Giới hạn và finding

- **Hosted model:** proof AI trong hồ sơ này là consumer cục bộ gửi
  callback qua dispatcher thật tới policy/engine thật. Việc một hosted
  model tự chọn tool, tự suy luận hay vận hành được chọn tool là
  **not evaluated** — hồ sơ này không dùng frame giả hay kết quả model
  làm oracle, và không suy ra capability đó từ callback proof.
- **Transport/wire công khai:** không có remote transport mới hay wire
  format ổn định (MCP hay dạng khác) nào được chứng minh:
  **not evaluated**. Seam đã chứng minh là publication JSON thuần +
  dispatcher do host tiêm trong cùng tiến trình host.
- **PostgreSQL/Databricks:** live **not evaluated** trong T06 (không có
  backend/credential lab được cấp cho attempt này); không suy parity mới,
  disposition kế thừa S48/p1-conformance. Toàn bộ bằng chứng ghi dùng
  SQLite file-backed lab.
- **Adapter ghi/execution ngoài lab:** adapter tham chiếu chỉ-đọc;
  đường ghi qua nó bị **refused** trước handler theo thiết kế. Strategy
  executor tham chiếu trong checkout là ví dụ của host, không nằm trong
  wheel core; hồ sơ chỉ claim seam dispatch + semantics đã kiểm ở §4.
- **Production:** không SLA, không pilot, không thử bộ SDK cho production,
  không cổng M4–M6 hay nội dung P4 nào được claim.
- **Failure môi trường đã biết:** live handshake omp thật fail với lý do
  môi trường (§4), nguyên trạng từ S58-T01; không phải finding của
  candidate P3 và không sửa trong attempt.
- Không yêu cầu và không claim: exactly-once tổng quát xuyên store,
  dedup ngoài miền request key/intent đã chốt, hay tương thích với schema
  sản phẩm khác ngoài fixture/profile đã ghi.

## 7. Kết luận theo capability

Bảy mục ROADMAP §P3 đều được quan sát trực tiếp trên candidate xác định
(§1) ở profile lab SQLite + consumer/adapter cài từ wheel: Adapter SDK
đọc ngoài core qua bề mặt 11 tên đã công bố, plugin architecture với
pin/đăng ký/activate tường minh, lifecycle hooks có mark không nhạy cảm,
custom execution strategies (inline mặc định, đã chọn thì `DISPATCH_REFUSED`
khi resolve/handoff hỏng, không fallback), security providers do host
nối với deny-khi-lỗi có bằng chứng, AI tool exposure qua catalog allowlist
+ callback thật với phân biệt rõ write/refusal/lỗi cấu hình/retry, và
tích hợp hệ sinh thái Python bằng package cài riêng (base không kéo
dependency, extra pydantic tùy chọn). Các disposition biên cần đọc đúng:
hosted model tự chọn tool, transport/MCP công khai và live
PostgreSQL/Databricks là **not evaluated** ở T06, không phải verified;
adapter ghi là **refused** theo thiết kế chỉ-đọc.

Hồ sơ này là bằng chứng nghiệm thu của worker cho review
R-S58-T06; nó không tự đánh dấu task `[x]`, không phải checkpoint
và không phải commit authorization.
