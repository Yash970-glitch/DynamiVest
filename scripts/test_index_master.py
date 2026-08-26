from backend.config.settings import FINEDGE_API_KEY
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.index import IndexAPI


def main():

    client = FinEdgeClient(FINEDGE_API_KEY)

    index_api = IndexAPI(client)

    data = index_api.get_index_master()

    print(data)


if __name__ == "__main__":
    main()