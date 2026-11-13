"""Utilidades compartidas para repositorios PostgreSQL."""

def execute_many(connection, query, parameters):
	with connection.cursor() as cursor:
		cursor.executemany(query, parameters)
