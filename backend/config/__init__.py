import pymysql

# 让 Django 的 mysql 后端使用纯 Python 的 PyMySQL 驱动
pymysql.install_as_MySQLdb()