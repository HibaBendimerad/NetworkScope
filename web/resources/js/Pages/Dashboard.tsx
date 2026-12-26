export default function Dashboard() {
    return (
        <div className="min-h-screen bg-gray-100 p-8">

            <header className="mb-8">
                <h1 className="text-3xl font-bold text-gray-800">
                    NetworkScope
                </h1>

                <p className="mt-2 text-gray-600">
                    Network Infrastructure Monitoring and Analysis
                </p>
            </header>

            <main className="rounded-xl bg-white p-8 shadow-sm">
                <h2 className="text-xl font-semibold text-gray-800">
                    Welcome to NetworkScope
                </h2>

                <p className="mt-3 text-gray-600">
                    Your network management platform is being prepared.
                </p>

                <div className="mt-6 rounded-lg bg-green-50 p-4">
                    <p className="font-medium text-green-700">
                        React + Laravel + Inertia are connected!
                    </p>
                </div>
            </main>

        </div>
    );
}