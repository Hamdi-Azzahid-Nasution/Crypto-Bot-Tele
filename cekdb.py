
from database.connection import test_connection


def main():
    try:
        result = test_connection()

        print("=" * 50)
        print("POSTGRESQL CONNECTION SUCCESSFUL")
        print("=" * 50)

        print(f"Database : {result['database_name']}")
        print(f"User     : {result['database_user']}")
        print(f"Time     : {result['server_time']}")

        print("=" * 50)

    except Exception as error:
        print("POSTGRESQL CONNECTION FAILED")
        print(f"Error: {error}")


if __name__ == "__main__":
    main()
