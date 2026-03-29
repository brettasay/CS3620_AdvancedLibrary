from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework import serializers
from .models import Author, Book, Loan


class AuthorSerializer(serializers.ModelSerializer):
    book_count = serializers.SerializerMethodField()

    class Meta:
        model = Author
        fields = ["id", "name", "email", "birth_date", "book_count"]

    def get_book_count(self, obj):
        return obj.books.count()

    def validate_name(self, value):
        if len(value.strip()) < 2:
            raise serializers.ValidationError("Author name must be at least 2 characters long.")
        return value


class BookNestedAuthorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = ["id", "name", "email"]


class BookSerializer(serializers.ModelSerializer):
    author = serializers.PrimaryKeyRelatedField(queryset=Author.objects.all())
    author_details = BookNestedAuthorSerializer(source="author", read_only=True)
    age_in_years = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = [
            "id",
            "title",
            "publication_date",
            "isbn",
            "copies_available",
            "author",
            "author_details",
            "age_in_years",
        ]

    def get_age_in_years(self, obj):
        return max(0, timezone.now().date().year - obj.publication_date.year)

    def validate_isbn(self, value):
        if not value.isdigit():
            raise serializers.ValidationError("ISBN must contain only numbers.")
        if len(value) not in [10, 13]:
            raise serializers.ValidationError("ISBN must be 10 or 13 digits long.")
        return value

    def validate_copies_available(self, value):
        if value < 0:
            raise serializers.ValidationError("Copies available cannot be negative.")
        return value


class LoanBookNestedSerializer(serializers.ModelSerializer):
    author = BookNestedAuthorSerializer(read_only=True)

    class Meta:
        model = Book
        fields = ["id", "title", "isbn", "author"]


class LoanBorrowerNestedSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "email"]


class LoanSerializer(serializers.ModelSerializer):
    borrower = serializers.HiddenField(default=serializers.CurrentUserDefault())
    borrower_details = LoanBorrowerNestedSerializer(source="borrower", read_only=True)
    book_details = LoanBookNestedSerializer(source="book", read_only=True)

    class Meta:
        model = Loan
        fields = [
            "id",
            "book",
            "book_details",
            "borrower",
            "borrower_details",
            "loan_date",
            "returned",
        ]

    def validate(self, attrs):
        book = attrs.get("book")

        if self.instance is None:
            if book.copies_available < 1:
                raise serializers.ValidationError(
                    {"book": "This book is currently unavailable for loan."}
                )

        return attrs

    def create(self, validated_data):
        book = validated_data["book"]
        book.copies_available -= 1
        book.save()
        return super().create(validated_data)

    def update(self, instance, validated_data):
        previous_returned = instance.returned
        updated_instance = super().update(instance, validated_data)

        if not previous_returned and updated_instance.returned:
            book = updated_instance.book
            book.copies_available += 1
            book.save()

        return updated_instance