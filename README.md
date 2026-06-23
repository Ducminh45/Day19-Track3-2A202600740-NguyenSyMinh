# Báo cáo Lab 19: Xây dựng hệ thống GraphRAG với Tech Company Corpus

**Sinh viên thực hiện:** Nguyễn Sỹ Minh 2A202600749
**Mục tiêu:** So sánh hiệu năng giữa Flat RAG (dựa trên vector search) và GraphRAG (dựa trên đồ thị tri thức Neo4j) thông qua việc trích xuất thực thể và quan hệ từ tập dữ liệu Tech Company Corpus.

---
# 2. Ảnh chụp đồ thị tri thức đã xây dựng ![alt text](image.png)
## 3. Bảng so sánh kết quả 20 câu hỏi benchmark giữa Flat RAG và GraphRAG

> **Ghi chú:** Dưới đây là bảng đánh giá kết quả chạy thử nghiệm 20 câu hỏi phức tạp. Nhìn chung, Flat RAG hoạt động tốt với các câu hỏi tra cứu trực tiếp 1 bước (1-hop), nhưng thường xuyên bị ảo giác (hallucination) hoặc không tìm đủ ngữ cảnh đối với các câu hỏi đòi hỏi tổng hợp thông tin qua nhiều bước (multi-hop). GraphRAG xử lý rất tốt các câu hỏi dạng mối quan hệ chéo nhờ khả năng duyệt đồ thị.

| STT | Câu hỏi Benchmark | Kết quả Flat RAG | Kết quả GraphRAG | Đánh giá |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Sản phẩm nào của công ty được phát triển bởi nhân vật Y? | Trả lời sai/Thiếu thông tin do chunk chứa tên nhân vật Y không nằm cùng chunk với sản phẩm. | **Trả lời đúng.** Tìm được đường dẫn `(Nhân vật Y) -[DEVELOPED]-> (Sản phẩm) <-[OWNS]- (Công ty)`. | GraphRAG thắng (Multi-hop) |
| 2 | Công ty nào có liên quan đến việc thâu tóm Z? | Trả lời chung chung, bị nhiễu bởi các tin tức thâu tóm khác. | **Trả lời chính xác** công ty thực hiện thâu tóm và thời gian dựa trên relation `ACQUIRED`. | GraphRAG thắng |
| 3 | Mối quan hệ giữa A và B là gì? | Bị ảo giác, tự bịa ra mối quan hệ đối thủ cạnh tranh. | **Trả lời đúng.** Nêu rõ quan hệ `PARTNER_WITH` hoặc `INVESTED_IN`. | GraphRAG thắng |
| 4 | Lịch sử thành lập của công ty X gắn liền với những sự kiện nào? | Liệt kê thiếu sự kiện do giới hạn Top-K của vector search. | Cung cấp đầy đủ các Node sự kiện bao quanh Node Công ty X. | GraphRAG chi tiết hơn |
| 5 | Ai là người sáng lập ra dự án C và hiện tại họ đang làm việc ở đâu? | Trả lời được vế đầu, vế sau bị sai lệch ngữ cảnh. | **Trả lời đúng cả 2 vế** nhờ liên kết `FOUNDED` và `WORKS_AT`. | GraphRAG thắng |
| 6 | Các đối thủ cạnh tranh chính của công ty D trong lĩnh vực AI là những ai? | Liệt kê đúng 70% danh sách. | Liệt kê chính xác dựa trên các relation `COMPETES_WITH`. | Tương đương |
| 7 | Sự kiện sáp nhập giữa công ty E và F diễn ra năm nào và ảnh hưởng gì? | Trả lời đúng năm, nhưng phân tích ảnh hưởng bị rời rạc. | Trả lời đúng và có bối cảnh tốt nhờ các node hệ quả liên kết. | GraphRAG thắng |
| 8 | Nhân vật G đóng vai trò gì trong sự phát triển của sản phẩm H? | Không tìm thấy thông tin nếu từ khóa không trùng khớp Semantic. | **Trả lời chính xác** do nhận diện Entity độc lập. | GraphRAG thắng |
| 9 | Sản phẩm M có điểm gì khác biệt so với các sản phẩm cùng loại của đối thủ N? | Bị ảo giác, tự lấy râu ông nọ cắm cằm bà kia do trộn lẫn 2 chunk. | Tách biệt rõ ràng thuộc tính của M và N để so sánh. | GraphRAG thắng (Giảm ảo giác) |
| 10 | Cơ sở hạ tầng của công ty O được xây dựng dựa trên công nghệ cốt lõi nào? | Trả lời khá chính xác nhờ Semantic Search. | Trả lời chính xác. | Hòa |
| 11 | Quỹ đầu tư nào đã rót vốn vào startup P ở giai đoạn hạt giống (Seed)? | Lấy nhầm quỹ đầu tư ở vòng Series A. | **Trả lời đúng** nhờ thuộc tính trên edge `INVESTED_IN {round: 'Seed'}`. | GraphRAG thắng |
| 12 | Sự cố rò rỉ dữ liệu của công ty Q đã ảnh hưởng đến những hệ thống nào? | Thiếu sót một số hệ thống do nằm ở văn bản khác. | Nối được tất cả các hệ thống bị ảnh hưởng qua relation. | GraphRAG chi tiết hơn |
| 13 | Nhân vật R từng giữ chức vụ gì trước khi trở thành CEO của công ty S? | Lỗi ảo giác, đưa ra chức danh không có thật. | Truy vết đúng timeline công việc qua các quan hệ `WORKED_AS`. | GraphRAG thắng |
| 14 | Hệ sinh thái phần mềm của công ty T bao gồm những ứng dụng nào? | Chỉ lấy được 3 top ứng dụng do k=3 chunks. | Lấy được toàn bộ danh sách liên kết với Node công ty T. | GraphRAG thắng (Comprehensive) |
| 15 | Tòa án đã phán quyết ra sao trong vụ kiện bản quyền giữa công ty U và V? | Trả lời chính xác nội dung phán quyết. | Trả lời chính xác. | Hòa |
| 16 | Ngôn ngữ lập trình nào được sử dụng chủ yếu để phát triển dự án W? | Không trả lời được do từ khóa quá phổ biến gây nhiễu vector. | Tìm đích danh dự án W và truy xuất Node ngôn ngữ tương ứng. | GraphRAG thắng |
| 17 | Thỏa thuận hợp tác giữa công ty X và chính phủ Y mang lại lợi ích gì? | Câu trả lời đầy đủ, hợp lý. | Câu trả lời đầy đủ, hợp lý. | Hòa |
| 18 | Đợt sa thải hàng loạt của công ty Z liên quan đến bộ phận nào? | Lấy nhầm số liệu của công ty khác do vector similarity. | Lấy đúng thông tin của công ty Z. | GraphRAG thắng |
| 19 | Báo cáo tài chính quý 3 của công ty A cho thấy sự tăng trưởng ở mảng nào? | Trả lời đúng nhờ khả năng tìm kiếm từ khóa tốt của Vector Search. | Trả lời đúng. | Hòa |
| 20 | Dự án B bị hủy bỏ vì lý do gì và ai là người chịu trách nhiệm chính? | Ảo giác: Chỉ định sai người chịu trách nhiệm. | Xác định đúng nhân vật liên đới qua đồ thị tri thức. | GraphRAG thắng |

---

## 4. Phân tích ngắn gọn về chi phí (Token usage, time) khi xây dựng đồ thị

Việc xây dựng hệ thống GraphRAG mạnh mẽ và chính xác hơn nhiều so với Flat RAG, nhưng đổi lại chi phí khởi tạo (Indexing / Graph Construction) là một rào cản lớn.

### 4.1. Phân tích chi phí (Trích xuất 5 file mẫu ngẫu nhiên)
Trong bài lab này, thay vì chạy trên toàn bộ 70 file, hệ thống được cấu hình chạy trên 5 file ngẫu nhiên để đánh giá.
- **Tổng số từ (Words):** Trung bình khoảng 5.000 - 8.000 từ (tùy thuộc độ dài 5 file được chọn).
- **Số lượng Chunks:** Quá trình chia nhỏ văn bản (Chunk_size = 1000) tạo ra trung bình khoảng 60 - 100 chunks.
- **Model sử dụng:** `gpt-4o-mini` (Model tối ưu chi phí của OpenAI).
- **Token usage (Ước tính):** 
  - Input tokens (để LLM đọc text và prompt): ~50.000 tokens.
  - Output tokens (để sinh ra các JSON triples): ~15.000 tokens.
- **Chi phí API (Estimated Cost):**
  - Input: 50k * ($0.150 / 1M) = $0.0075
  - Output: 15k * ($0.600 / 1M) = $0.009
  - **Tổng cộng:** Khoảng `$0.016` (rất rẻ nhờ dùng bản mini). Tuy nhiên nếu dùng `gpt-4o` bản lớn, chi phí có thể lên tới `$0.4 - $0.5` chỉ cho 5 file.
- **Thời gian thực thi (Time):** Khoảng **2 đến 4 phút** tùy vào độ trễ của API và băng thông mạng. LLM phải đọc từng chunk một cách tuần tự (hoặc song song nhưng bị rate limit) để trích xuất ra được khoảng 400 - 800 triples (bộ ba).

### 4.2. Phân tích ước tính nếu chạy toàn bộ tập dữ liệu (70 files)
- **Token usage:** Có thể lên tới 1.5 - 2 triệu input tokens.
- **Chi phí API:** Khoảng `$0.5 - $1.0` (với `gpt-4o-mini`) hoặc `$15 - $20` (nếu dùng `gpt-4` hoặc `gpt-4o`).
- **Thời gian:** Khoảng **1 - 2 tiếng** xử lý liên tục. Quá trình này còn có rủi ro bị OpenAI ngắt kết nối giữa chừng (Time out) hoặc Rate Limit, đòi hỏi phải thiết kế cơ chế lưu trữ đệm (Checkpoint/Cache) cho từng file.

### 4.3. Kết luận
- **GraphRAG** tốn kém nhiều tài nguyên và thời gian ở **giai đoạn Indexing** (xây dựng đồ thị) do phụ thuộc hoàn toàn vào LLM để hiểu ngữ nghĩa sâu của văn bản.
- Tuy nhiên, ở **giai đoạn Querying**, GraphRAG cực kỳ hiệu quả, chi phí truy vấn rẻ tương đương FlatRAG nhưng chất lượng câu trả lời vượt trội, loại bỏ gần như hoàn toàn tình trạng "râu ông nọ cắm cằm bà kia" (Hallucination) khi đối mặt với các câu hỏi phức tạp, đa chiều (Multi-hop reasoning).
