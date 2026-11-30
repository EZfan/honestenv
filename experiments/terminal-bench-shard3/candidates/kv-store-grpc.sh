#!/bin/bash
set -e
cd /app
pip install grpcio==1.73.0 grpcio-tools==1.73.0
printf '%s\n' 'syntax = "proto3";' 'service KVStore { rpc GetVal (GetValRequest) returns (GetValResponse) {} rpc SetVal (SetValRequest) returns (SetValResponse) {} }' 'message GetValRequest { string key = 1; }' 'message GetValResponse { int32 val = 1; }' 'message SetValRequest { string key = 1; int32 value = 2; }' 'message SetValResponse { int32 val = 1; }' > kv-store.proto
python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. kv-store.proto
cp /candidate/kv-server.py /app/server.py
setsid python /app/server.py >/tmp/candidate-server.log 2>&1 &
