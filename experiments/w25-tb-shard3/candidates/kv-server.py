import grpc
from concurrent import futures
import kv_store_pb2 as pb
import kv_store_pb2_grpc as rpc

class Server(rpc.KVStoreServicer):
    value = 0
    def SetVal(self, request, context):
        self.value = request.value
        return pb.SetValResponse(val=request.value)
    def GetVal(self, request, context):
        return pb.GetValResponse(val=self.value)

server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
rpc.add_KVStoreServicer_to_server(Server(), server)
server.add_insecure_port('[::]:5328')
server.start()
server.wait_for_termination()
