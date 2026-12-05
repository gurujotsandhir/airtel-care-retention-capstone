ASPECTS = ["overall", "food quality", "service", "ambience"]
ALLOWED = {"positive", "negative", "neutral", "not applicable"}

records = [
    {"review_id": 1, "overall": "positive", "food quality": "positive", "service": "positive", "ambience": "positive"},
    {"review_id": 2, "overall": "negative", "food quality": "negative", "service": "negative", "ambience": "negative"},
    {"review_id": 3, "overall": "positive", "food quality": "positive", "service": "negative", "ambience": "not applicable"},
    {"review_id": 4, "overall": "neutral", "food quality": "positive", "service": "negative", "ambience": "neutral"},
    {"review_id": 5, "overall": "positive", "food quality": "positive", "service": "neutral", "ambience": "positive"},
    {"review_id": 6, "overall": "negative", "food quality": "negative", "service": "negative", "ambience": "not applicable"},
    {"review_id": 7, "overall": "positive", "food quality": "positive", "service": "slow", "ambience": "positive"},
    {"review_id": 8, "overall": "positive", "food quality": "neutral", "service": "positive", "ambience": "negative"},
]


def summarise_aspects(records):
    negatives = {aspect: 0 for aspect in ASPECTS}
    needs_review = []
    main_issue = None
    #positives = ["positive" , "neutral" , "not applicable"]
    # TODO: count valid negative labels and collect invalid review_ids
    for record in records:
        for aspect in ASPECTS:
            if record[aspect] in ALLOWED and record[aspect] == "negative" :
                negatives[aspect] += 1
            elif record[aspect] not in ALLOWED:
                needs_review.append(record['review_id'])

    # TODO: pick the main issue from the three aspects (not overall)
    main_issue = max(negatives , key=negatives.get)

    return negatives, main_issue, needs_review


if __name__ == "__main__":
    negatives, main_issue, needs_review = summarise_aspects(records)
    print("negatives =", negatives)
    print("main_issue =", main_issue)
    print("needs_review =", needs_review)

