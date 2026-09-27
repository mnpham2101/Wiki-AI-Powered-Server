import shutil
import chromadb

# 1. Nếu bạn lưu ChromaDB cục bộ trong 1 thư mục (ví dụ thư mục './chroma_db' hoặc './data')
DB_PATH = "./chroma_db"  # <-- Đổi tên thư mục này cho đúng với project của bạn

try:
    client = chromadb.PersistentClient(path=DB_PATH)

    # Lấy danh sách collection và xóa sạch
    collections = client.list_collections()
    if not collections:
        print("ChromaDB đang trống, không có collection nào.")
    else:
        for col in collections:
            print(f"Đang xóa collection: {col.name}")
            client.delete_collection(name=col.name)
        print("Đã xóa sạch dữ liệu trong ChromaDB thành công!")

except Exception as e:
    print(f"Lỗi: {e}")