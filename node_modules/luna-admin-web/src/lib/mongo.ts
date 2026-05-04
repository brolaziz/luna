import { Db, MongoClient } from "mongodb";

const globalForMongo = globalThis as unknown as {
  mongoClient?: MongoClient;
};

export async function getMongoDb(): Promise<Db> {
  const uri = (process.env.MONGO_URL ?? "").trim();
  if (!uri) throw new Error("MONGO_URL kerak");
  const dbName = (process.env.MONGO_DB_NAME ?? "luna").trim() || "luna";
  if (!globalForMongo.mongoClient) {
    globalForMongo.mongoClient = new MongoClient(uri);
    await globalForMongo.mongoClient.connect();
  }
  return globalForMongo.mongoClient.db(dbName);
}
