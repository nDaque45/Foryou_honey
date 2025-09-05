from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
import mysql.connector
from rapidfuzz import process, fuzz

class Database:
    """Handles database connection and queries."""

    def __init__(self, host="127.0.0.1", user="root", password="mypassword", database="sales"):
        self.host = host
        self.user = user
        self.password = password
        self.database = database

    def connect(self):
        return mysql.connector.connect(
            host=self.host,
            user=self.user,
            password=self.password,
            database=self.database
        )

    def fetch_movies(self, query=""):
        db = self.connect()
        cursor = db.cursor(dictionary=True)

        # Always fetch all products + branches
        cursor.execute("""
            SELECT 
                p.product_name,
                p.price,
                b.branch_name
            FROM branch_products bp
            JOIN products p ON p.product_id = bp.product_id
            JOIN branches b ON b.branch_id = bp.branch_id
        """)
        results = cursor.fetchall()
        cursor.close()
        db.close()

        if not query:
            return {"results": results, "did_you_mean": ""}

        # Build choices for fuzzy match
        choices = [f"{r['product_name']} {r['branch_name']}" for r in results]

        # Use RapidFuzz to find best matches
        matches = process.extract(query, choices, scorer=fuzz.WRatio, limit=5)

        best_choices = [m[0] for m in matches if m[1] >= 60]  # threshold 60%
        filtered = [r for r in results if f"{r['product_name']} {r['branch_name']}" in best_choices]

        # Find top suggestion for "Did you mean"
        did_you_mean = ""
        if not filtered and matches:
            # pick top match even if <60%
            did_you_mean = matches[0][0].split()[0]  # just the product name

        return {"results": filtered, "did_you_mean": did_you_mean}

class MovieApp:
    """Flask app with OOP structure."""

    def __init__(self):
        self.app = Flask(__name__)
        CORS(self.app)
        self.db = Database()
        self.setup_routes()

    def setup_routes(self):
        @self.app.route('/')
        def home():
            return render_template('hm.html')

        @self.app.route('/movies', methods=['GET', 'POST'])
        def movies():
            query = ""
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                query = data.get('query', '').strip()
            else:
                query = request.args.get('query', '').strip()

            data = self.db.fetch_movies(query)
            return jsonify(data)

        # 🔥 New autocomplete endpoint (fixed for junction table)
        @self.app.route('/suggest', methods=['GET'])
        def suggest():
            q = request.args.get('q', '').strip().lower()
            prefix = request.args.get('prefix', 'true').lower() == 'true'
            if not q:
                return jsonify([])

            db = self.db.connect()
            cursor = db.cursor()

            # Search both products and branches through the junction table
            cursor.execute("""
                SELECT DISTINCT p.product_name AS name
                FROM branch_products bp
                JOIN products p ON p.product_id = bp.product_id
                JOIN branches b ON b.branch_id = bp.branch_id
                WHERE LOWER(p.product_name) LIKE %s
                UNION
                SELECT DISTINCT b.branch_name AS name
                FROM branch_products bp
                JOIN products p ON p.product_id = bp.product_id
                JOIN branches b ON b.branch_id = bp.branch_id
                WHERE LOWER(b.branch_name) LIKE %s
                ORDER BY name ASC
                LIMIT 3
            """, (q + '%', q + '%'))

            suggestions = [row[0] for row in cursor.fetchall()]
            cursor.close()
            db.close()
            return jsonify(suggestions)

    def run(self, debug=True, port=5000):
        self.app.run(debug=debug, port=port)


if __name__ == "__main__":
    movie_app = MovieApp()
    movie_app.run()