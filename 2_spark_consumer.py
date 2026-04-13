import os
import sys
import subprocess
import pyspark

# ==========================================
# 0. ENVIRONMENT & COMPATIBILITY SETTINGS
# ==========================================
# WSL JAVA 17 Configuration
os.environ["JAVA_HOME"] = "/usr/lib/jvm/java-17-openjdk-amd64"
os.environ["PATH"] = os.environ["JAVA_HOME"] + "/bin:" + os.environ["PATH"]

# Set PySpark to use the current Python executable
os.environ["PYSPARK_PYTHON"] = sys.executable
os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable

# FIX: Prevent Spark version mismatch (TypeError: 'JavaPackage' object is not callable)
# This forces PySpark to use its own bundled JARs (v4.0+) instead of any older 
# system-wide Spark installation (like v3.x) pointed to by a global SPARK_HOME.
os.environ["SPARK_HOME"] = os.path.dirname(pyspark.__file__)

print(f"✅ PySpark environment set for Java 17 at: {os.environ['JAVA_HOME']}")
print(f"✅ Forced SPARK_HOME to pip-installed PySpark: {os.environ['SPARK_HOME']}")

from pyspark.sql import SparkSession
from pyspark.sql.functions import col, from_json, current_timestamp
from pyspark.sql.types import StructType, StructField, StringType, IntegerType, DoubleType
from delta import configure_spark_with_delta_pip

# ==========================================
# 1. LOCAL KAFKA SETTINGS
# ==========================================
BOOTSTRAP_SERVER = 'localhost:9092' 
KAFKA_TOPIC = 'youtube_stream'

# ==========================================
# 2. SPARK INITIALIZATION (SMART VERSIONING)
# ==========================================
spark_version = pyspark.__version__

# Spark 4.x dropped Scala 2.12 support, so we dynamically set the correct one
scala_version = "2.13" if spark_version.startswith("4") else "2.12"
kafka_package = f"org.apache.spark:spark-sql-kafka-0-10_{scala_version}:{spark_version}"

print(f"🔄 Detected PySpark v{spark_version}. Requesting Scala {scala_version} Kafka Package...")

# Local bind for Spark
os.environ["SPARK_LOCAL_IP"] = "127.0.0.1"

builder = SparkSession.builder \
    .appName("YouTubeLocalStreaming") \
    .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension") \
    .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog") \
    .config("spark.driver.extraJavaOptions", "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED") \
    .config("spark.executor.extraJavaOptions", "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED")

try:
    spark = configure_spark_with_delta_pip(builder, extra_packages=[kafka_package]).getOrCreate()
except TypeError as e:
    # Fallback to manual package configuration if configure_spark_with_delta_pip has issues
    import delta
    delta_version = delta.__version__
    print(f"⚠️ Falling back to manual package config. Delta version: {delta_version}")
    builder = builder.config("spark.jars.packages", f"io.delta:delta-spark_{scala_version}:{delta_version},{kafka_package}")
    spark = builder.getOrCreate()

spark.sparkContext.setLogLevel("WARN") 

# ==========================================
# 3. SCHEMA & STREAMING
# ==========================================
schema = StructType([
    StructField("video_id", StringType(), True),
    StructField("title", StringType(), True),
    StructField("category_id", StringType(), True),
    StructField("views", IntegerType(), True),
    StructField("likes", IntegerType(), True),
    StructField("comments", IntegerType(), True),
    StructField("timestamp", DoubleType(), True)
])

df = spark.readStream \
    .format("kafka") \
    .option("kafka.bootstrap.servers", BOOTSTRAP_SERVER) \
    .option("subscribe", KAFKA_TOPIC) \
    .option("startingOffsets", "earliest") \
    .load()

parsed_df = df.selectExpr("CAST(value AS STRING)") \
    .select(from_json(col("value"), schema).alias("data")) \
    .select("data.*") \
    .withColumn("processed_at", current_timestamp())

print("\n⏳ Spark Consumer Initialized. Waiting for local data...\n")

query = parsed_df.writeStream \
    .format("delta") \
    .outputMode("append") \
    .option("checkpointLocation", "./checkpoints/youtube") \
    .start("./delta_youtube_table")

query.awaitTermination()