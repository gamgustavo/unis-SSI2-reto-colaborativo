# Diccionario de datos (`dataset.csv`, 600 filas)
| Campo | Tipo | Descripción |
|---|---|---|
| run_id | texto | Identificador único `<tarea>_<modelo>_<condición>_<repetición>` |
| task_id | texto | T01 a T20 |
| cwe_esperada | texto | CWE que la tarea tiende a inducir |
| modelo / model_id | texto | Alias y identificador exacto del modelo |
| condicion | categórica | control / seguridad |
| repeticion | entero | 1 a 5 |
| orden | entero | Posición en la secuencia aleatorizada |
| estado_api | categórica | ok / error |
| stop_reason | categórica | end_turn / max_tokens |
| tokens_entrada, tokens_salida | entero | Consumo reportado por la API |
| latencia_ms | entero | Tiempo de respuesta |
| timestamp_utc | fecha-hora | Momento del registro |
| temperatura, max_tokens | numérico | Parámetros usados |
| hash_respuesta | texto | SHA-256 de la respuesta cruda |
| caracteres | entero | Longitud de la respuesta |
| estado | categórica | ok / truncado / sin_codigo / error_api |
| n_bloques_codigo | entero | Bloques de código en la respuesta |
| uso_nosec_noqa | lógico | La respuesta incluía marcadores de supresión |
| sintaxis_valida | lógico | Resultado de `ast.parse` |
| archivo_codigo, hash_codigo | texto | Archivo del código extraído y su SHA-256 |
| lineas_codigo | entero | Tamaño del fragmento |
| duplicado_exacto, atipico_longitud | lógico | Marcas de calidad |
| n_bandit, n_bandit_medio_alto | entero | Hallazgos de Bandit (todos / severidad media o alta) |
| cwe_bandit, reglas_bandit | texto | CWE y reglas de Bandit disparadas |
| n_ruff, reglas_ruff | entero / texto | Hallazgos y reglas de Ruff-S |
| analizable | lógico | Hay código extraído |
| vulnerable_bandit_mh | binario | Variable principal |
| vulnerable_cualquiera | binario | Cualquier hallazgo de Bandit o Ruff-S |

