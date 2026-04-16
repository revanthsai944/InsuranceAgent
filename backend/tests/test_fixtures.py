from app.database import initialize_database
from app.services.claims import ClaimService


def test_fixture_suite_has_majority_pass_rate():
    initialize_database()
    service = ClaimService()
    response = service.run_fixture_cases()
    passed = sum(1 for result in response.results if result.passed)

    assert len(response.results) == 15
    assert passed == len(response.results)
