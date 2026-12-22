<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

class ModifyUrlColumn extends Migration
{
    /**
     * Run the migrations.
     *
     * @return void
     */
    public function up()
    {
        Schema::table('my_layouts', function (Blueprint $table) {
            $table->text('url')->change();
            $table->dropUnique('my_layouts_url_unique');
            $table->renameColumn('url', 'meta');
        });
        
        Schema::table('my_patterns', function (Blueprint $table) {
            $table->text('url')->change();
            $table->dropUnique('my_patterns_url_unique');
            $table->renameColumn('url', 'meta');
        });
    }
    
    /**
     * Reverse the migrations.
     *
     * @return void
     */
    public function down()
    {
        Schema::table('my_layouts', function (Blueprint $table) {
            $table->string('meta')->change();
            $table->renameColumn('meta', 'url');
            $table->unique('url');
        });
        
        Schema::table('my_patterns', function (Blueprint $table) {
            $table->string('meta')->change();
            $table->renameColumn('meta', 'url');
            $table->unique('url');
        });
    }
}
