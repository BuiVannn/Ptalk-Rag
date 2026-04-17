#!/bin/bash
set -e

echo "=========================================="
echo "🚀 BẮT ĐẦU QUÁ TRÌNH REBUILD RAG PIPELINE"
echo "=========================================="

echo -e "\n[1/4] TẠO CHUNKS TỪ CÁC TÀI LIỆU RAW..."
python Scripts/build_chunks.py

echo -e "\n[2/4] UPDATE CƠ SỞ DỮ LIỆU SQLITE..."
python Scripts/build_db.py

echo -e "\n[3/4] VECTOR HOÁ CÁC ĐOẠN VĂN (EMBEDDING)..."
python Scripts/embed.py

echo -e "\n[4/4] BƠM VÀO QDRANT VECTOR DB..."
python Scripts/index_qdrant.py

echo -e "\n🎉 QUÁ TRÌNH HOÀN TẤT THÀNH CÔNG!"
