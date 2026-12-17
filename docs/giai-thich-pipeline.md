# Giải thích dự án Commodity ELT Pipeline và Dashboard

Tài liệu này dựa trên mã nguồn local tại thời điểm kiểm tra ngày 16/12/2026. Mục tiêu là giúp người mới hiểu toàn bộ dòng dữ liệu và giải thích được phần dashboard của Member 4. Thiết kế của hệ thống và kết quả kiểm tra thực tế được phân biệt ở cuối tài liệu.

## 1. Dự án giải quyết bài toán gì?

Dự án thu thập dữ liệu liên quan đến ba hàng hóa: vàng (GOLD), khí tự nhiên (NATGAS) và dầu WTI (OIL). Dữ liệu đi qua các bước lưu trữ, làm sạch, tổng hợp và phân tích; cuối cùng dashboard cho phép người dùng xem biểu đồ, lựa chọn khung thời gian và đọc các chỉ số.

Có hai nhóm dữ liệu được xử lý riêng:

| Loại | Ý nghĩa | Nguồn chính theo thiết kế | Đơn vị |
|---|---|---|---|
| Spot | Giá của chính hàng hóa | Sifting.io | GOLD: USD/oz; NATGAS: USD/MMBtu; OIL: USD/bbl |
| ETF | Giá quỹ được dùng làm đại diện cho hàng hóa | Alpaca: GLD, UNG, USO | USD/share |

Spot và ETF không có cùng ý nghĩa hay đơn vị: ví dụ giá một ounce vàng không phải giá một cổ phiếu GLD. Hệ thống ghi `feed_type` để phân biệt hai chuỗi. Tiingo là nguồn dự phòng trong các trường hợp connector hỗ trợ; không nên hiểu rằng nó chắc chắn thay thế được mọi dữ liệu spot hoặc ETF.

## 2. Toàn cảnh kiến trúc

### Sơ đồ phân công và luồng phối hợp

![Sơ đồ phối hợp của các thành viên trong nhóm](pipeline-team.svg)

Đọc từ trái sang phải: M1 lấy và nạp dữ liệu, M2 xử lý, M3 cung cấp API, M4 trình bày cho người dùng. M5 phụ trách hợp đồng và phần LLM tùy chọn.

```mermaid
flowchart LR
    A["Nguồn: Sifting / Alpaca / Tiingo"] --> B["M1: Airflow + ingestion"]
    B --> C["PostgreSQL: raw"]
    C --> D["M2: clean"]
    D --> E["M2: mart + kiểm tra chất lượng"]
    E --> F["M3: FastAPI + phân tích"]
    F --> G["M4: Streamlit + Plotly"]
    F --> H["M5: LLM tùy chọn"]
    H --> G
```

ELT là **Extract → Load → Transform**: lấy dữ liệu, nạp vào cơ sở dữ liệu, rồi biến đổi trong cơ sở dữ liệu. Ba lớp `raw`, `clean`, `mart` giúp tách dữ liệu đầu vào, dữ liệu đã làm sạch và dữ liệu phục vụ phân tích.

| Thành viên | Trách nhiệm | Tệp/thư mục tiêu biểu |
|---|---|---|
| M1 | Lấy dữ liệu, kiểm soát quota, nạp raw, điều phối Airflow | `ingestion/`, `airflow/dags/commodity_elt_dag.py` |
| M2 | Làm sạch, tổng hợp và kiểm tra chất lượng | `transform/sql/`, `sql/` |
| M3 | API, truy vấn dữ liệu và phân tích định lượng | `api/main.py`, `api/db.py`, `api/analysis.py` |
| M4 — phần của bạn | Giao diện dashboard, bộ lọc, biểu đồ và kết nối API | `dashboard/app.py`, `dashboard/requirements.txt` |
| M5 | Hợp đồng dữ liệu, phối hợp kiến trúc và LLM tùy chọn | `api/schemas.py`, `api/llm_optional.py`, các contract liên quan |

## 3. M1: lấy dữ liệu và điều phối

### 3.1. Airflow và DAG

Airflow là công cụ lập lịch và theo dõi công việc. DAG `commodity_elt_pipeline` mô tả chuỗi bốn task:

```text
extract_and_load_raw → run_cleaning_transform → refresh_marts → run_data_quality_checks
```

DAG được cấu hình chạy lúc 00:00 và 12:00 UTC (`0 */12 * * *`), `catchup=False`. Mỗi task có tối đa hai lần thử lại, cách nhau năm phút. Khi một task chưa thành công, không thể coi các bước phía sau của lượt chạy đó đã hoàn thành.

### 3.2. Lấy dữ liệu và nạp raw

Task đầu xác định cửa sổ 48 giờ kết thúc tại thời điểm thích hợp của lượt chạy, không vượt quá giờ hiện tại. Sau đó task duyệt hai feed và ba mã tài sản, gọi connector tương ứng và nạp kết quả vào `raw.commodity_prices_raw`.

Một bản ghi có các trường quan trọng: `symbol`, `feed_type`, `source`, `interval`, `ts_utc`, `open`, `high`, `low`, `close`, `volume` và `raw_payload`. UTC là múi giờ chuẩn dùng xuyên suốt pipeline. Trước khi ghi, DAG kiểm tra mã, feed, interval và thời gian có phù hợp với yêu cầu hay không. Các giới hạn quota giúp kiểm soát số lần gọi nhà cung cấp.

Nếu key thiếu hoặc nhà cung cấp lỗi, bước lấy dữ liệu có thể thất bại. Việc dashboard hiển thị dữ liệu cũ từ API không chứng minh ingestion mới vừa chạy thành công.

## 4. PostgreSQL: RAW → CLEAN → MART

![Minh họa dữ liệu đi qua ba lớp RAW, CLEAN và MART](pipeline-data.svg)

### 4.1. RAW: lưu dữ liệu đầu vào

`raw.commodity_prices_raw` chứa các bản ghi đã được ingestion nạp, bao gồm nguồn và payload gốc. Có dữ liệu raw giúp truy vết bản ghi đến từ đâu khi xử lý hoặc kiểm tra kết quả.

### 4.2. CLEAN: chuẩn hóa và chọn bản ghi

SQL `transform/sql/01_clean_hourly.sql` chuyển dữ liệu sang `clean.commodity_prices_hourly`:

1. Quy thời điểm về đầu giờ UTC, giữ riêng từng `symbol` và `feed_type`.
2. Loại các bản ghi có giá thiếu, không dương hoặc vi phạm quan hệ OHLC: `high` phải không nhỏ hơn `open` và `close`; `low` phải không lớn hơn hai giá đó.
3. Xử lý volume thiếu hoặc âm về 0 trong bước chuẩn hóa.
4. Nếu có nhiều bản ghi cho cùng tài sản, feed và giờ, dùng quy tắc ưu tiên nguồn chính, rồi nguồn Tiingo dự phòng; tiếp theo ưu tiên interval và bản ghi được nạp gần hơn.
5. Ghi hoặc cập nhật theo khóa `(symbol, feed_type, ts_utc)`.

### 4.3. MART: chuẩn bị dữ liệu để đọc

SQL `transform/sql/02_build_marts.sql` tạo hai bảng chính:

| Bảng | Vai trò |
|---|---|
| `mart.commodity_prices_agg` | Các nến 12 giờ, ngày, tuần, tháng và chỉ số đi kèm, tách theo tài sản và feed. |
| `mart.monthly_summary` | Giá đóng trung bình, giá thấp/cao, lợi suất tháng và số điểm dữ liệu theo tháng. |

Khi gộp các bản ghi vào một kỳ: **open** là giá mở đầu tiên; **high** là giá cao nhất; **low** là giá thấp nhất; **close** là giá đóng cuối cùng; **volume** là tổng volume của kỳ. Mốc thời gian của các bucket dùng UTC.

### 4.4. Kiểm tra chất lượng

SQL `transform/sql/03_quality_checks.sql` kiểm tra, trong số các điều kiện khác: các cặp hàng hóa/feed có dữ liệu trong mart và bảng tháng; giá hợp lệ; quan hệ OHLC đúng; số điểm tháng dương; và đủ các khung 12 giờ/ngày/tuần/tháng cho cặp có dữ liệu clean. Nếu vi phạm, script phát sinh lỗi để Airflow đánh dấu task thất bại.

## 5. M3: FastAPI và các chỉ số

FastAPI là lớp trung gian giữa database và dashboard. Nó nhận bộ lọc và trả dữ liệu JSON theo cấu trúc thống nhất trong `api/schemas.py`.

| Endpoint | Công dụng |
|---|---|
| `GET /api/v1/health` | Báo ứng dụng đang trả lời và trạng thái cấu hình database/LLM. Các cờ cấu hình không tự chứng minh kết nối database hoặc LLM hoạt động. |
| `GET /api/v1/assets` | Danh sách tài sản, đơn vị và ETF tương ứng. |
| `GET /api/v1/prices` | Chuỗi nến và chỉ số theo `symbol`, `feed`, `granularity`, `month`. |
| `GET /api/v1/monthly-summary` | Tổng hợp tháng theo tài sản và feed. |
| `GET /api/v1/analysis` | Chỉ số định lượng cho bộ lọc. |
| `POST /api/v1/analysis/llm` | Yêu cầu tạo bình luận LLM tùy chọn. |

Swagger của backend nhóm: https://commodity-elt-pipeline.onrender.com/docs. Tại đó có thể xem tham số và thử các endpoint.

### 5.1. Giải thích chỉ số

- **Latest close:** giá đóng của bản ghi cuối trong tập dữ liệu được chọn; không có nghĩa là giá thị trường hiện tại theo thời gian thực.
- **Period return:** `(giá đóng cuối - giá đóng đầu) / giá đóng đầu × 100%`. Ví dụ đầu kỳ 100, cuối kỳ 110 thì lợi suất là 10%. Nếu chỉ có một điểm, chỉ số này không thể hiện thay đổi theo thời gian.
- **MA7:** trung bình giá đóng của tối đa bảy kỳ gần nhất trong cùng tài sản, feed và khung thời gian. Một kỳ có thể là 12 giờ, một ngày, một tuần hoặc một tháng tùy lựa chọn; khi mới bắt đầu có thể dùng dưới bảy kỳ.
- **Volatility:** độ lệch chuẩn mẫu của phần trăm thay đổi giá trong cửa sổ tối đa bảy kỳ; trong giao diện không quy đổi theo năm. Khi thiếu đủ quan sát, giá trị có thể không có.
- **Trend:** giá đóng mới nhất lớn hơn MA7 → `Bullish`, nhỏ hơn → `Bearish`, bằng nhau hoặc MA7 thiếu → `Neutral`. Đây là quy tắc phân loại đơn giản trong mã, không phải dự báo chắc chắn.
- **Monthly return:** so sánh giá mở đầu tháng với giá đóng cuối tháng; khác công thức period return vì period return dùng giá **đóng đầu** và **đóng cuối** tập được chọn.

## 6. M4 — phần dashboard của bạn

![Minh họa một lượt sử dụng dashboard và đường đi của yêu cầu](pipeline-dashboard.svg)

### 6.1. Dashboard đứng ở đâu?

Dashboard là frontend Streamlit, dùng Plotly vẽ biểu đồ. Dashboard không trực tiếp thực hiện ingestion hay chạy SQL làm sạch. Trong chế độ API, dashboard gửi yêu cầu HTTP đến `API_BASE_URL`; backend đọc mart rồi trả kết quả về cho giao diện.

Ví dụ: chọn **Gold → Spot → Daily**. Dashboard yêu cầu giá, phân tích và tổng hợp tháng cho `GOLD`, `spot`, `daily`. Backend trả JSON; dashboard dùng các trường trong JSON để vẽ và hiển thị. Nếu sau đó chọn ETF, dashboard đổi feed sang `etf`, dùng đơn vị USD/share và nhãn GLD.

### 6.2. Những chức năng trên màn hình

| Mục | Vai trò và cách giải thích |
|---|---|
| **Select Commodity** | Chọn Gold, NatGas hoặc Oil; mã gửi đi lần lượt là GOLD, NATGAS, OIL. |
| **Graph Feed Mode** | Chọn Spot hay ETF; mỗi loại dùng chuỗi và đơn vị riêng. |
| **Timeframe** | Mỗi nến đại diện cho 12 giờ, ngày, tuần hoặc tháng. |
| **Data source** | API gọi backend; Demo tạo dữ liệu giả lập. Trong mã local hiện tại API được chọn mặc định. Demo không phải giá thị trường. |
| **Refresh data** | Chạy lại giao diện và yêu cầu dữ liệu API. Không trực tiếp kích hoạt Airflow hoặc bảo đảm nguồn giá đã được cập nhật. |
| **Month Slice** | Lọc tháng theo dữ liệu có sẵn; với tuần, bộ lọc dựa vào tháng của mốc bắt đầu tuần UTC. |
| **Đồ thị nến** | Cho thấy open, high, low, close theo thời gian. Đường MA7 thể hiện trung bình của tối đa bảy kỳ. |
| **Analysis** | Hiển thị Latest Close, Period Return, Volatility và Trend, cùng các dòng tóm tắt từ API. |
| **Monthly summary** | Bảng tổng hợp các tháng với trung bình, biên giá, lợi suất và số điểm. |
| **Generate Optional LLM Commentary** | Nếu API báo LLM đã bật, người dùng có thể yêu cầu phần bình luận tùy chọn. LLM không cần thiết để vẽ biểu đồ hoặc tính các KPI cơ bản. |

### 6.3. Cách dashboard xử lý trường hợp không thuận lợi

`api_request()` kiểm tra lỗi kết nối, HTTP và JSON không hợp lệ. Giao diện có thể hiển thị cảnh báo hoặc lỗi; khi không có điểm giá, hiển thị thông báo thay cho biểu đồ. Phản hồi analysis 404 được xử lý như không có dữ liệu phân tích cho bộ lọc. Vì vậy khi thấy thông báo trống, cần kiểm tra cả bộ lọc, dữ liệu mart và phản hồi API; không nên mặc định kết luận giao diện bị lỗi.

Chế độ Demo tạo các điểm dữ liệu giả lập và thông báo rõ là demo. Demo có ích khi thiết kế giao diện, nhưng không được dùng để chứng minh pipeline hoặc nguồn giá thực chạy đúng.

### 6.4. M4 phụ thuộc gì từ các thành viên khác?

| Phụ thuộc | Dashboard cần gì? | Nếu có vấn đề |
|---|---|---|
| M1 | Ingestion lấy và nạp dữ liệu đúng feed, mã và thời gian. | Dữ liệu có thể cũ hoặc thiếu. |
| M2 | Mart được cập nhật đúng OHLC và chỉ số. | Biểu đồ, bảng, MA7 hoặc volatility có thể trống hoặc sai. |
| M3 | Endpoint hoạt động và trả đúng schema. | Dashboard có thể báo lỗi kết nối, HTTP hoặc dữ liệu không hợp lệ. |
| M5 | Nếu dùng LLM, endpoint và nhà cung cấp hoạt động. | Chỉ phần bình luận tùy chọn bị ảnh hưởng; các biểu đồ/KPI có thể vẫn dùng được. |

### 6.5. Cách trình bày phần việc khi báo cáo

Bạn có thể trình bày theo luồng: “Em xây dựng dashboard bằng Streamlit và Plotly. Người dùng chọn hàng hóa, feed, khung thời gian và tháng. Dashboard gọi FastAPI thay vì truy vấn trực tiếp database, sau đó hiển thị biểu đồ nến, MA7, chỉ số phân tích và bảng tháng. Em tách rõ spot với ETF và có chế độ demo được gắn nhãn dữ liệu giả. Em cũng xử lý các trường hợp API lỗi hoặc không có dữ liệu.”

## 7. M5: LLM tùy chọn

Backend chỉ bật đường xử lý LLM khi có `LLM_API_KEY`. Khi có dữ liệu phân tích, mã xây dựng prompt từ các chỉ số đã tính; nhà cung cấp trả bình luận bằng văn bản. Key chỉ nên được cấu hình trong môi trường của backend, không đưa vào mã nguồn hoặc chia sẻ công khai.

LLM là dịch vụ ngoài nên có thể trả lỗi hoặc quá tải. HTTP 503 từ nhà cung cấp không chứng minh dashboard hay cơ sở dữ liệu lỗi. Mã local hiện có cơ chế thử lại có giới hạn với 503; việc sửa mã không bảo đảm nhà cung cấp luôn sẵn sàng và chỉ có hiệu lực ở môi trường đã triển khai phiên bản tương ứng.

## 8. Chạy local và triển khai

Thiết kế Compose gồm PostgreSQL, Airflow init/webserver/scheduler, FastAPI và dashboard. Trong Compose mặc định, dashboard gọi `http://api:8000`; khi triển khai riêng, `API_BASE_URL` cần trỏ tới địa chỉ backend mà dashboard truy cập được.

Môi trường test trước đó dùng cổng dashboard `18501` và PostgreSQL `55432` để tránh xung đột. Dashboard local được cấu hình gọi backend Render, do đó nó có thể hiển thị dữ liệu từ xa ngay cả khi PostgreSQL và API local đang dừng. Không mặc định suy ra dữ liệu Render và database local là cùng một tập dữ liệu.

Các biến quan trọng: `DATABASE_URL` cho backend/ingestion; `SIFTING_API_KEY`, `ALPACA_API_KEY`, `ALPACA_SECRET_KEY`, và nếu dùng nguồn dự phòng là `TIINGO_API_KEY`; `API_BASE_URL` cho dashboard; `LLM_API_KEY` và `LLM_MODEL` cho chức năng LLM tùy chọn. Giá trị bí mật phải được giữ trong môi trường hoặc `.env` không commit.

## 9. Những gì đã kiểm tra và những gì chưa thể kết luận

Trong các lần kiểm tra trước, dashboard local đã hiển thị biểu đồ và bảng từ API Render; endpoint giá/tổng hợp/phân tích đã trả HTTP 200. Một bộ kiểm thử trên nhánh local đạt **92 passed, 26 skipped**, và check GitHub của cùng thay đổi đã thành công. Các bài bị bỏ qua không được tính là đã kiểm thử thành công.

Lần chạy Airflow local trước đó gặp lỗi thiếu Sifting API key ở task lấy dữ liệu, do đó chưa chứng minh được một lượt pipeline local mới chạy đủ từ ingestion đến kiểm tra chất lượng. LLM trên Render từng trả HTTP 503 từ nhà cung cấp; cần kiểm tra lại thực tế sau khi cấu hình và triển khai phiên bản phù hợp. Log Streamlit thu được chủ yếu là log khởi động, không ghi chi tiết từng thao tác người dùng.

## 10. Từ điển ngắn

| Thuật ngữ | Giải thích |
|---|---|
| Pipeline | Chuỗi bước xử lý dữ liệu có thứ tự. |
| DAG | Đồ thị mô tả các task và quan hệ phụ thuộc trong Airflow. |
| Ingestion | Lấy dữ liệu từ nguồn ngoài và nạp vào hệ thống. |
| Schema / contract | Quy ước cấu trúc, tên trường và kiểu dữ liệu giữa các phần. |
| OHLCV | Open, High, Low, Close, Volume: mở, cao nhất, thấp nhất, đóng và khối lượng. |
| Feed | Nhóm dữ liệu `spot` hoặc `etf`; cần giữ tách biệt. |
| Mart | Lớp dữ liệu đã được chuẩn bị để phân tích và phục vụ ứng dụng. |
| API endpoint | Đường dẫn backend nhận yêu cầu và trả kết quả. |
| JSON | Định dạng dữ liệu trao đổi giữa dashboard và API. |
| UTC | Múi giờ chuẩn dự án dùng để xác định và nhóm thời điểm. |
| LLM | Mô hình ngôn ngữ tạo văn bản; ở đây là chức năng bình luận tùy chọn. |
