# %% [markdown]
# # Lab Day 19: Xây dựng hệ thống GraphRAG với Tech Company Corpus

# %%
# Install required libraries if not already installed (uncomment below lines if needed)
# !pip install networkx matplotlib neo4j openai pandas langchain langchain-openai langchain-community langchain-chroma python-dotenv chromadb tiktoken

import os
import glob
from dotenv import load_dotenv

# Load environment variables (e.g., OPENAI_API_KEY)
load_dotenv()

# Cấu hình Neo4j
NEO4J_URI = "bolt://localhost:7687"
NEO4J_USERNAME = "neo4j"
NEO4J_PASSWORD = "password123"

# Kiểm tra OPENAI_API_KEY
if not os.environ.get("OPENAI_API_KEY"):
    print("WARNING: Chưa cấu hình OPENAI_API_KEY. Vui lòng thêm vào file .env hoặc set biến môi trường.")

# %% [markdown]
# ## 1. Chuẩn bị dữ liệu (Data Loading)
# Chúng ta sẽ chạy trên 5 documents ngẫu nhiên để tiết kiệm thời gian và chi phí API thay vì chạy toàn bộ 70 file.

# %%
import random
DATASET_DIR = "dataset"
file_paths = glob.glob(os.path.join(DATASET_DIR, "*.txt"))

# Chọn ngẫu nhiên 5 file
if len(file_paths) > 5:
    sample_files = random.sample(file_paths, 5)
else:
    sample_files = file_paths

documents = []
for path in sample_files:
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
        documents.append({"source": path, "content": content})

print(f"Đã load {len(documents)} documents.")

# Chia nhỏ văn bản (Chunking)
from langchain.text_splitter import RecursiveCharacterTextSplitter

text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
chunks = []
for doc in documents:
    splits = text_splitter.split_text(doc["content"])
    for i, split in enumerate(splits):
        chunks.append({
            "source": doc["source"],
            "chunk_id": i,
            "text": split
        })

print(f"Tổng số chunks: {len(chunks)}")

# %% [markdown]
# ## 2. Triển khai Flat RAG (Để so sánh)
# Khởi tạo Vector Database (ChromaDB) với OpenAIEmbeddings.

# %%
from langchain_openai import OpenAIEmbeddings
from langchain_community.vectorstores import Chroma
from langchain.docstore.document import Document

embeddings = OpenAIEmbeddings()

# Chuyển đổi chunks thành format Document của Langchain
lc_docs = [Document(page_content=c["text"], metadata={"source": c["source"]}) for c in chunks]

# Xóa thư mục vector_db cũ nếu có để tránh trùng lặp khi chạy lại
import shutil
if os.path.exists("./chroma_db"):
    shutil.rmtree("./chroma_db")

print("Đang tạo Vector Store (Flat RAG)...")
vectorstore = Chroma.from_documents(documents=lc_docs, embedding=embeddings, persist_directory="./chroma_db")
retriever = vectorstore.as_retriever(search_kwargs={"k": 3})
print("Hoàn tất tạo Vector Store.")

from langchain_openai import ChatOpenAI
from langchain.prompts import PromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser

llm = ChatOpenAI(model_name="gpt-4o-mini", temperature=0) # Dùng gpt-4o-mini cho rẻ và nhanh

flat_rag_prompt = PromptTemplate.from_template(
    "Bạn là một trợ lý AI. Hãy trả lời câu hỏi dựa trên các thông tin ngữ cảnh sau:\n\n{context}\n\nCâu hỏi: {question}\n\nTrả lời:"
)

def format_docs(docs):
    return "\n\n".join(doc.page_content for doc in docs)

flat_rag_chain = (
    {"context": retriever | format_docs, "question": RunnablePassthrough()}
    | flat_rag_prompt
    | llm
    | StrOutputParser()
)

def ask_flat_rag(question):
    return flat_rag_chain.invoke(question)

# %% [markdown]
# ## 3. Trích xuất Thực thể & Quan hệ (Indexing for GraphRAG)
# Dùng LLM để đọc từng chunk và trích xuất các bộ ba (Subject, Relation, Object).

# %%
import json
from pydantic import BaseModel, Field
from typing import List

class Triple(BaseModel):
    subject: str = Field(description="Thực thể 1 (Ví dụ: OpenAI)")
    relation: str = Field(description="Mối quan hệ (Ví dụ: FOUNDED_BY, PARTNER_WITH, HAS_PRODUCT)")
    object: str = Field(description="Thực thể 2 (Ví dụ: Sam Altman)")

class ExtractionResult(BaseModel):
    triples: List[Triple]

extraction_llm = llm.with_structured_output(ExtractionResult)

extraction_prompt = PromptTemplate.from_template(
    """Bạn là một chuyên gia phân tích dữ liệu và trích xuất đồ thị tri thức.
Nhiệm vụ của bạn là trích xuất các mối quan hệ (triples) từ đoạn văn bản sau.
Chỉ trích xuất các thông tin quan trọng về các công ty công nghệ, nhân vật, sản phẩm, địa điểm, sự kiện.

Đoạn văn bản:
{text}
"""
)

extraction_chain = extraction_prompt | extraction_llm

all_triples = []
print("Bắt đầu trích xuất thực thể và quan hệ (có thể mất vài phút)...")
for i, chunk in enumerate(chunks):
    print(f"Đang xử lý chunk {i+1}/{len(chunks)}...")
    try:
        result = extraction_chain.invoke({"text": chunk["text"]})
        all_triples.extend(result.triples)
    except Exception as e:
        print(f"Lỗi ở chunk {i+1}: {e}")

print(f"Hoàn tất. Trích xuất được {len(all_triples)} triples.")
# Preview 5 triples đầu tiên
for t in all_triples[:5]:
    print(f"({t.subject}) -[{t.relation}]-> ({t.object})")

# %% [markdown]
# ## 4. Xây dựng đồ thị trong Neo4j (Graph Construction)
# Chèn dữ liệu vừa trích xuất vào Neo4j bằng thư viện `neo4j`.

# %%
from neo4j import GraphDatabase

class GraphDBManager:
    def __init__(self, uri, user, password):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))

    def close(self):
        self.driver.close()

    def insert_triples(self, triples: List[Triple]):
        with self.driver.session() as session:
            for t in triples:
                # Chuẩn hóa tên thực thể (viết hoa chữ cái đầu, bỏ khoảng trắng thừa)
                sub = t.subject.strip().title()
                obj = t.object.strip().title()
                rel = t.relation.strip().upper().replace(" ", "_")
                
                # Bỏ qua nếu dữ liệu rỗng
                if not sub or not obj or not rel:
                    continue

                cypher = f"""
                MERGE (s:Entity {{id: $sub}})
                MERGE (o:Entity {{id: $obj}})
                MERGE (s)-[r:{rel}]->(o)
                """
                session.run(cypher, sub=sub, obj=obj)
                
    def clear_database(self):
         with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")

# Kết nối Neo4j
db = GraphDBManager(NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD)

# Tùy chọn: Xóa dữ liệu cũ
print("Xóa dữ liệu Neo4j cũ...")
db.clear_database()

print("Đang đẩy dữ liệu vào Neo4j...")
db.insert_triples(all_triples)
print("Hoàn tất xây dựng đồ thị!")

# %% [markdown]
# ## 5. Triển khai GraphRAG (Querying)
# Khi có câu hỏi, ta sẽ dùng LLM để xác định Entity chính -> Query Neo4j lấy 2-hop context -> Gọi LLM trả lời.

# %%
class EntityExtractionResult(BaseModel):
    entities: List[str]

entity_ext_llm = llm.with_structured_output(EntityExtractionResult)
entity_ext_prompt = PromptTemplate.from_template("Trích xuất danh sách các thực thể quan trọng nhất từ câu hỏi sau. \nCâu hỏi: {question}")
entity_ext_chain = entity_ext_prompt | entity_ext_llm

def get_graph_context(entities, driver):
    context = []
    with driver.session() as session:
        for ent in entities:
            # Traversal 2-hop (tìm kiếm các node lân cận với bán kính 2)
            cypher = """
            MATCH (start:Entity {id: $ent_name})-[r1]-(mid:Entity)-[r2]-(end:Entity)
            RETURN start.id AS start_node, type(r1) AS rel1, mid.id AS mid_node, type(r2) AS rel2, end.id AS end_node
            LIMIT 50
            """
            # Chạy query 1-hop bổ sung
            cypher_1hop = """
            MATCH (start:Entity {id: $ent_name})-[r1]-(mid:Entity)
            RETURN start.id AS start_node, type(r1) AS rel1, mid.id AS mid_node
            LIMIT 50
            """
            
            ent_title = ent.strip().title()
            
            # Thực thi 1-hop
            res_1hop = session.run(cypher_1hop, ent_name=ent_title)
            for record in res_1hop:
                context.append(f"({record['start_node']}) -[{record['rel1']}]-> ({record['mid_node']})")
                
            # Thực thi 2-hop
            res_2hop = session.run(cypher, ent_name=ent_title)
            for record in res_2hop:
                context.append(f"({record['start_node']}) -[{record['rel1']}]-> ({record['mid_node']}) -[{record['rel2']}]-> ({record['end_node']})")
    
    # Lọc trùng lặp
    return "\n".join(list(set(context)))

graph_rag_prompt = PromptTemplate.from_template(
    "Bạn là một trợ lý AI thông minh. Dưới đây là các thông tin trích xuất từ đồ thị tri thức (Graph Knowledge):\n\n{context}\n\nDựa vào các thông tin trên, hãy trả lời câu hỏi: {question}\n\nTrả lời:"
)
graph_rag_answer_chain = graph_rag_prompt | llm | StrOutputParser()

def ask_graph_rag(question):
    # Bước 1: Trích xuất thực thể
    ext_res = entity_ext_chain.invoke({"question": question})
    entities = ext_res.entities
    print(f" [GraphRAG] Detected Entities: {entities}")
    
    # Bước 2: Truy xuất Graph Context
    graph_context = get_graph_context(entities, db.driver)
    
    # Bước 3: Trả lời
    if not graph_context.strip():
        graph_context = "Không tìm thấy thông tin trong đồ thị."
        
    return graph_rag_answer_chain.invoke({"context": graph_context, "question": question})

# %% [markdown]
# ## 6. Đánh giá & So sánh (Evaluation)
# Chạy các câu hỏi test cho cả 2 hệ thống. Dưới đây là bộ 20 câu hỏi benchmark phức tạp để so sánh hiệu năng.

# %%
questions = [
    "Sản phẩm nào của công ty được phát triển bởi nhân vật Y?",
    "Công ty nào có liên quan đến việc thâu tóm Z?",
    "Mối quan hệ giữa A và B là gì?",
    "Lịch sử thành lập của công ty X gắn liền với những sự kiện nào?",
    "Ai là người sáng lập ra dự án C và hiện tại họ đang làm việc ở đâu?",
    "Các đối thủ cạnh tranh chính của công ty D trong lĩnh vực AI là những ai?",
    "Sự kiện sáp nhập giữa công ty E và công ty F diễn ra vào năm nào và có ảnh hưởng gì?",
    "Nhân vật G đóng vai trò gì trong sự phát triển của sản phẩm H?",
    "Sản phẩm M có điểm gì khác biệt so với các sản phẩm cùng loại của đối thủ N?",
    "Cơ sở hạ tầng của công ty O được xây dựng dựa trên công nghệ cốt lõi nào?",
    "Quỹ đầu tư nào đã rót vốn vào startup P ở giai đoạn hạt giống (Seed)?",
    "Sự cố rò rỉ dữ liệu của công ty Q đã ảnh hưởng đến những hệ thống nào?",
    "Nhân vật R từng giữ chức vụ gì trước khi trở thành CEO của công ty S?",
    "Hệ sinh thái phần mềm của công ty T bao gồm những ứng dụng nào?",
    "Tòa án đã phán quyết ra sao trong vụ kiện bản quyền giữa công ty U và V?",
    "Ngôn ngữ lập trình nào được sử dụng chủ yếu để phát triển dự án W?",
    "Thỏa thuận hợp tác giữa công ty X và chính phủ Y mang lại những lợi ích gì?",
    "Đợt sa thải hàng loạt của công ty Z liên quan đến bộ phận nào?",
    "Báo cáo tài chính quý 3 của công ty A cho thấy sự tăng trưởng ở mảng nào?",
    "Dự án B bị hủy bỏ vì lý do gì và ai là người chịu trách nhiệm chính?"
]

print("\n--- KẾT QUẢ ĐÁNH GIÁ ---")
for i, q in enumerate(questions):
    print(f"\n[{i+1}/20] Câu hỏi: {q}")
    
    flat_ans = ask_flat_rag(q)
    print(f"[Flat RAG]: {flat_ans}")
    
    graph_ans = ask_graph_rag(q)
    print(f"[Graph RAG]: {graph_ans}")
    print("-" * 50)

# db.close() # Nhớ đóng kết nối sau khi dùng xong
