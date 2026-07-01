#!/bin/bash
# Regenerates the gRPC Python stubs from services/app/protos/app.proto.
# Generated files are gitignored — run this after cloning and after any .proto edit.
set -e

OUT_DIR="services/app/app/grpc_api/generated"

mkdir -p "$OUT_DIR"
[ -f "$OUT_DIR/__init__.py" ] || touch "$OUT_DIR/__init__.py"

python -m grpc_tools.protoc \
  -I services/app/protos \
  --python_out="$OUT_DIR" \
  --grpc_python_out="$OUT_DIR" \
  --pyi_out="$OUT_DIR" \
  services/app/protos/app.proto

echo "Generated stubs in $OUT_DIR"
