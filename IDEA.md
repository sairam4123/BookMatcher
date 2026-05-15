This tool matches the books details from ITBooks.xlsx with the syllabus present in B.Tech.IT.pdf

Terminologies
Syllabus file = B.Tech.IT.pdf
Books file = ITBooks.xlsx

Step 1: Read the syllabus from syllabus file for every subject. The syllabus data starts from Page 24 in the Sfile.
Since it contains the syllabus for every possible subject, the following list shows the list of subjects to extract:
[labs are excluded]
1 sem - all subjects except Induction
2 sem - all subjects
3 sem - all subjects 
4 sem - all subjects
5 sem - CS3551, CS3591, CS3691, IT3501, CCS335, CCS334
6 sem - CCS356, CCS372, CCS370, CCS336, CCW332
7 sem - GE3791, GE3752, AI3021, OHS352

Step 2: Read the ITBooks.xlsx and extract out the books, it contains the ISBN, Title, Author, Publication, Currency and Price.
Sort the books by lowest pricing with currency sort being: INR, EU, USD, UKP.

Step 3: Using multiple concurrent I/O, use books API to fetch the categories, Table of Contents, etc. 
The extracted data is stored in a SQLiteDB.

Step 4: Match each book from the extracted book details with each subject on the syllabus. You shall optimize it as you wish. 

Step 5: Store top 200 books that matches well with the syllabus as a Excel file.